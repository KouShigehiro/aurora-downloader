"""FanBox (pixiv FANBOX) 提取器（api.fanbox.cc REST API）.

实现思路（2026-09 实测）:
- 单帖: GET api.fanbox.cc/post.info?postId={id} → {"body": {"post": {...}}}，
  附件在 post["body"]["files"] 中，每条自带 name/extension/size 与绝对 url
  （downloads.fanbox.cc 直链，免费内容匿名可下）。
- 图片帖兼容 body.imageMap（dict）/ body.images（二维数组）/ body.fileMap 旧结构。
- 作者批量: post.paginateCreator?creatorId={cid} → {"body": {"pageUrls": [...]}}，
  逐页 GET（形如 post.listCreator?...&limit=10）→ {"body": {"posts": [...]}}。
- 前置条件: 请求需带 Origin/Referer: https://fanbox.cc 头；
  会员内容必须配置 FANBOXSESSID Cookie；post.info 接口限流较严，
  已内置串行间隔与 403 冷却重试。
"""
from __future__ import annotations

import re
import threading
import time
from urllib.parse import parse_qs, urlparse

from ..logbus import get_logger
from ..models import ENGINE_HTTP, SITE_LABELS, FileItem, Site, WorkItem
from . import registry
from .base import BaseExtractor, ExtractError

log = get_logger("aurora.extractor.fanbox")

_API = "https://api.fanbox.cc"
_API_INTERVAL = 1.5          # 接口调用最小间隔（秒），避免 post.info 限流
_ARCHIVE_EXT = ("zip", "7z", "rar")
_MEDIA_EXT = ("mp4", "webm", "mov", "mkv", "m4v", "mp3", "wav", "m4a", "flac", "ogg")


class FanboxExtractor(BaseExtractor):
    site = Site.FANBOX
    label = SITE_LABELS[Site.FANBOX]
    patterns = [
        re.compile(r"https?://(?:www\.)?fanbox\.cc/@(?P<creator>[^/?#]+)/posts/(?P<pid>\d+)"),
        re.compile(r"https?://(?P<creator2>[a-z0-9\-_]+)\.fanbox\.cc/posts/(?P<pid2>\d+)"),
        re.compile(r"https?://(?:www\.)?fanbox\.cc/@(?P<creator3>[^/?#]+)/?(?:posts)?/?(?:[?#].*)?$"),
        re.compile(r"https?://(?P<creator4>[a-z0-9\-_]+)\.fanbox\.cc/?(?:posts)?/?(?:[?#].*)?$"),
    ]

    def __init__(self) -> None:
        self._api_lock = threading.Lock()
        self._last_api_ts = 0.0

    def domain_hint(self) -> str:
        return "fanbox.cc"

    def _api_headers(self) -> dict[str, str]:
        return {
            "Origin": "https://fanbox.cc",
            "Referer": "https://fanbox.cc/",
            "Accept": "application/json, text/plain, */*",
        }

    def _raise_for_status(self, resp, url: str) -> None:
        if resp.status_code == 403:
            raise ExtractError(
                "FanBox 接口返回 403：可能是会员限定内容（请在「设置 → 登录凭证」"
                "配置 FANBOXSESSID Cookie），也可能是接口限流，请稍后重试")
        super()._raise_for_status(resp, url)

    def _api_get(self, path: str, params: dict) -> dict:
        """串行 + 最小间隔调用接口；遭遇 403 限流时退避重试（最长约 30 秒）。"""
        with self._api_lock:
            data = None
            for attempt in range(3):
                wait = _API_INTERVAL - (time.monotonic() - self._last_api_ts)
                if wait > 0:
                    time.sleep(wait)
                self._last_api_ts = time.monotonic()
                try:
                    data = self.get_json(f"{_API}/{path}", self._api_headers(), params=params)
                    break
                except ExtractError as exc:
                    if "403" not in str(exc) or attempt >= 2:
                        raise
                    delay = 8.0 * (attempt + 1)   # 8s、16s 退避
                    log.info("FanBox 接口 403（限流），%.0f 秒后重试: %s", delay, path)
                    time.sleep(delay)
        if not isinstance(data, dict):
            raise ExtractError("FanBox 返回数据格式异常")
        return data

    # ------------------------------------------------------------------
    def resolve(self, url: str) -> list[WorkItem]:
        for i, key in ((0, "pid"), (1, "pid2")):
            m = self.patterns[i].search(url)
            if m:
                return [self._resolve_single(m.group(key))]
        for i, key in ((2, "creator3"), (3, "creator4")):
            m = self.patterns[i].search(url)
            if m:
                return self._resolve_creator(m.group(key))
        raise ExtractError("无法识别的 FanBox 链接")

    # ------------------------------------------------------------------
    def _resolve_single(self, post_id: str) -> WorkItem:
        post = self._post_info(post_id)
        creator_id = str(post.get("creatorId") or (post.get("user") or {}).get("userId") or "")
        return self._work_from_post(post, creator_id)

    def _post_info(self, post_id: str) -> dict:
        data = self._api_get("post.info", {"postId": post_id})
        body = data.get("body")
        post = body.get("post") if isinstance(body, dict) else None
        if not isinstance(post, dict) or not post:
            raise ExtractError(
                "FanBox 帖子不存在或需要登录。会员内容请在「设置 → 登录凭证」配置 FANBOXSESSID Cookie")
        return post

    def _work_from_post(self, post: dict, creator_id: str) -> WorkItem:
        user = post.get("user") or {}
        pid = str(post.get("id") or "")
        cover = post.get("coverImageUrl") or ""
        if not cover:
            cov = post.get("cover")
            if isinstance(cov, dict):
                cover = cov.get("url") or ""
        kind = "image"
        body = post.get("body") or {}
        entries: list[dict] = [e for e in (body.get("files") or []) if isinstance(e, dict)]
        entries += [e for e in (body.get("fileMap") or {}).values() if isinstance(e, dict)]
        for entry in entries:
            ext = str(entry.get("extension") or "").lower()
            name = str(entry.get("name") or "").lower()
            if ext in _ARCHIVE_EXT or name.endswith(tuple(f".{e}" for e in _ARCHIVE_EXT)):
                kind = "zip"
                break
            if ext in _MEDIA_EXT:
                kind = "video"
        return WorkItem(
            site=self.site, work_id=pid,
            page_url=f"https://www.fanbox.cc/@{creator_id}/posts/{pid}",
            title=(post.get("title") or f"FanBox 帖子 {pid}").strip(),
            author=user.get("name") or creator_id,
            author_id=str(user.get("userId") or creator_id),
            thumbnail_url=cover,
            engine=ENGINE_HTTP, kind=kind,
            extra={"creator_id": creator_id, "post_id": pid},
        )

    # ------------------------------------------------------------------
    def _resolve_creator(self, creator_id: str) -> list[WorkItem]:
        from ..config import ConfigStore
        limit = max(1, int(ConfigStore.get().batch_limit))

        data = self._api_get("post.paginateCreator", {"creatorId": creator_id})
        body = data.get("body")
        page_urls: list = []
        if isinstance(body, dict):
            page_urls = body.get("pageUrls") or []
        elif isinstance(body, list):
            page_urls = body

        works: list[WorkItem] = []
        if page_urls:
            for page_url in page_urls:
                if len(works) >= limit:
                    break
                parsed = urlparse(str(page_url))
                params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
                data = self._api_get(parsed.path.lstrip("/") or "post.listCreator", params)
                posts = (data.get("body") or {}).get("posts") or []
                for post in posts:
                    if not isinstance(post, dict):
                        continue
                    works.append(self._work_from_post(post, creator_id))
                    if len(works) >= limit:
                        break
        else:
            # 兜底：直接请求第一页
            data = self._api_get("post.listCreator", {"creatorId": creator_id, "limit": 10})
            posts = (data.get("body") or {}).get("posts") or []
            for post in posts:
                if not isinstance(post, dict):
                    continue
                works.append(self._work_from_post(post, creator_id))
                if len(works) >= limit:
                    break

        if not works:
            raise ExtractError(
                "未获取到该创作者的帖子。可能创作者 ID 无效；若为会员内容请在设置中配置 FANBOXSESSID Cookie")
        if len(works) >= limit:
            log.info("FanBox: 已达批量上限 %d 个作品", limit)
        return works

    # ------------------------------------------------------------------
    def files(self, work: WorkItem) -> None:
        post = self._post_info(work.work_id)
        pid = work.work_id

        if work.title.startswith("FanBox 帖子") and post.get("title"):
            work.title = post["title"].strip() or work.title
        user = post.get("user") or {}
        if user.get("name"):
            work.author = user["name"]
        if not work.thumbnail_url and post.get("coverImageUrl"):
            work.thumbnail_url = post["coverImageUrl"]

        body = post.get("body") or {}
        headers = {"Referer": "https://fanbox.cc/"}
        files: list[FileItem] = []
        seen: set[str] = set()

        def add(url: str, name: str, size: int = 0) -> None:
            if url and url not in seen:
                seen.add(url)
                files.append(self.make_file(url, name, headers, size=size))

        # 1) files（当前 API：自带绝对 url/name/extension/size）
        for entry in body.get("files") or []:
            if not isinstance(entry, dict):
                continue
            fid = str(entry.get("id") or "")
            ext = str(entry.get("extension") or "")
            name = str(entry.get("name") or "")
            if ext and name and not name.lower().endswith("." + ext.lower()):
                name = f"{name}.{ext}"
            name = name or f"{fid}.{ext or 'bin'}"
            url = entry.get("url") or \
                f"https://downloads.fanbox.cc/files/post/{pid}/{fid}.{ext or 'bin'}"
            add(str(url), name, int(entry.get("size") or 0))

        # 2) imageMap（旧结构: {imageId: {extension, ...}}）
        for img_id, entry in (body.get("imageMap") or {}).items():
            if not isinstance(entry, dict):
                entry = {"id": img_id}
            ext = entry.get("extension") or "png"
            url = entry.get("originalUrl") or entry.get("url") or \
                f"https://downloads.fanbox.cc/images/post/{pid}/{img_id}.{ext}"
            add(str(url), f"{img_id}.{ext}")

        # 3) images 二维数组（旧结构）
        for row in body.get("images") or []:
            for entry in (row if isinstance(row, list) else [row]):
                if isinstance(entry, dict) and entry.get("id"):
                    ext = entry.get("extension") or "png"
                    add(f"https://downloads.fanbox.cc/images/post/{pid}/{entry['id']}.{ext}",
                        f"{entry['id']}.{ext}")

        # 4) fileMap（旧结构）
        for entry in (body.get("fileMap") or {}).values():
            if not isinstance(entry, dict) or not entry.get("id"):
                continue
            fid = entry["id"]
            name = entry.get("name") or f"{fid}.{entry.get('extension') or 'bin'}"
            url = entry.get("downloadUrl") or entry.get("url") or \
                f"https://downloads.fanbox.cc/files/{fid}"
            add(str(url), name, int(entry.get("size") or 0))

        if not files:
            raise ExtractError("该帖子没有可下载的图片或附件（可能为纯文本或嵌入内容）")
        work.files = files


registry.register(FanboxExtractor())
