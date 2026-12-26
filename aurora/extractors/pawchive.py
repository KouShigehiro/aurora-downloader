"""pawchive.pw 提取器（Kemono 架构公共归档站，免登录）.

实现思路（2026-09 实测）:
- 站点 API 与 Kemono 一致: /api/v1/{service}/user/{cid}/posts 分页列举，
  /api/v1/{service}/user/{cid}/post/{pid} 获取单帖详情（返回扁平 JSON）。
- 帖子 JSON 中 file / attachments / videos 的 path 形如 /ba/93/{hash}.jpeg，
  真实直链 = https://file.pawchive.pw/data{path}（基址也可从帖子 HTML 页提取）。
- 创作者名从帖子 HTML 页 og:title（"..." by XXX from ...）或 post__user-name 节点提取。
- 压缩包(.zip/.7z/.rar)与视频按普通文件直接下载。
"""
from __future__ import annotations

import re
from html import unescape
from urllib.parse import unquote

from ..logbus import get_logger
from ..models import ENGINE_HTTP, SITE_LABELS, FileItem, Site, WorkItem
from . import registry
from .base import BaseExtractor, ExtractError

log = get_logger("aurora.extractor.pawchive")

_API = "https://pawchive.pw/api/v1"
_BASE = "https://pawchive.pw"
_DEFAULT_FILE_BASE = "https://file.pawchive.pw"
_POSTS_PER_PAGE = 50


class PawchiveExtractor(BaseExtractor):
    site = Site.PAWCHIVE
    label = SITE_LABELS[Site.PAWCHIVE]
    patterns = [
        re.compile(r"https?://(?:www\.)?pawchive\.pw/(?P<service>[a-z]+)/user/(?P<cid>[^/?#]+)(?:/post/(?P<pid>[^/?#]+))?"),
    ]

    def __init__(self) -> None:
        self._file_base: str | None = None      # 文件服务器基地址（进程级缓存）
        self._creator_names: dict[str, str] = {}

    def domain_hint(self) -> str:
        return "pawchive.pw"

    def resolve(self, url: str) -> list[WorkItem]:
        service, cid, pid = self._parse_url(url)
        if pid:
            post = self._fetch_post(service, cid, pid)
            author, _ = self._page_meta(service, cid, pid)
            return [self._work_from_post(service, cid, post, author)]
        return self._resolve_creator(service, cid)

    # ------------------------------------------------------------------
    # URL 解析
    # ------------------------------------------------------------------

    def _parse_url(self, url: str):
        m = self.patterns[0].search(url)
        if not m:
            raise ExtractError("无法识别的 Pawchive 链接")
        return m.group("service"), m.group("cid"), m.group("pid")

    # ------------------------------------------------------------------
    # 解析入口
    # ------------------------------------------------------------------

    def _resolve_creator(self, service: str, cid: str) -> list[WorkItem]:
        from ..config import ConfigStore
        limit = max(1, int(ConfigStore.get().batch_limit))
        works: list[WorkItem] = []
        author = ""
        offset = 0
        while len(works) < limit:
            data = self.get_json(f"{_API}/{service}/user/{cid}/posts", params={"o": offset})
            if not isinstance(data, list) or not data:
                break
            if not author:
                first_pid = str(data[0].get("id") or "")
                if first_pid:
                    author, _ = self._page_meta(service, cid, first_pid)
            for post in data:
                works.append(self._work_from_post(service, cid, post, author or cid))
                if len(works) >= limit:
                    break
            offset += _POSTS_PER_PAGE
            if len(data) < _POSTS_PER_PAGE:
                break
        if not works:
            raise ExtractError("未找到该创作者的帖子（ID 无效或暂无可下载内容）")
        if len(works) >= limit:
            log.info("Pawchive: 已达批量上限 %d 个作品", limit)
        return works

    def _fetch_post(self, service: str, cid: str, pid: str) -> dict:
        data = self.get_json(f"{_API}/{service}/user/{cid}/post/{pid}")
        if isinstance(data, dict):
            # 实测返回扁平 JSON（无 "post" 包装），兼容旧格式
            post = data.get("post")
            return post if isinstance(post, dict) else data
        raise ExtractError("Pawchive 返回数据格式异常")

    def _page_meta(self, service: str, cid: str, pid: str) -> tuple[str, str]:
        """从帖子 HTML 页提取 (创作者名, 文件服务器基址)，按创作者缓存。"""
        key = f"{service}:{cid}"
        name = self._creator_names.get(key, "")
        base = self._file_base or ""
        if name and base:
            return name, base
        try:
            html = self.get_html(f"{_BASE}/{service}/user/{cid}/post/{pid}")
        except ExtractError as exc:
            log.debug("Pawchive 帖子页抓取失败: %s", exc)
            return name or cid, base or _DEFAULT_FILE_BASE
        if not name:
            m = re.search(r'<meta property="og:title" content="([^"]+)"', html)
            if m:
                m2 = re.search(r"by\s+([^\s]+)\s+from", unescape(m.group(1)))
                if m2:
                    name = m2.group(1)
            if not name:
                m3 = re.search(r'class="post__user-name"[^>]*>([^<]+)<', html)
                if m3:
                    name = m3.group(1).strip()
            if name:
                self._creator_names[key] = name
        if not base:
            m4 = re.search(r"https?://[a-zA-Z0-9.\-]+(?=/data/)", html)
            if m4:
                base = m4.group(0)
                self._file_base = base
                log.info("Pawchive 文件服务器: %s", base)
        return name or cid, base or _DEFAULT_FILE_BASE

    @staticmethod
    def _build_url(base: str, path: str) -> str:
        """path 形如 /ba/93/{hash}.jpeg → {base}/data/ba/93/{hash}.jpeg。"""
        if path.startswith("http"):
            return path
        if path.startswith("/data/"):
            return base.rstrip("/") + path
        path = path if path.startswith("/") else "/" + path
        return base.rstrip("/") + "/data" + path

    # ------------------------------------------------------------------
    # 作品与文件
    # ------------------------------------------------------------------

    def _work_from_post(self, service: str, cid: str, post: dict, author: str = "") -> WorkItem:
        pid = str(post.get("id") or "")
        title = (post.get("title") or "").strip()
        if not title:
            content = re.sub(r"<[^>]+>", " ", post.get("content") or "")
            title = re.sub(r"\s+", " ", content).strip()[:60]
        thumbnail = ""
        file_info = post.get("file") or {}
        if file_info.get("path"):
            thumbnail = self._build_url(self._file_base or _DEFAULT_FILE_BASE,
                                        str(file_info["path"]))
        kind = "image"
        for att in post.get("attachments") or []:
            if str(att.get("name", "")).lower().endswith((".zip", ".7z", ".rar")):
                kind = "zip"
        if post.get("videos"):
            kind = "video"
        return WorkItem(
            site=self.site, work_id=pid, page_url=f"{_BASE}/{service}/user/{cid}/post/{pid}",
            title=title or f"{service} post {pid}",
            author=author or cid, author_id=cid,
            thumbnail_url=thumbnail, engine=ENGINE_HTTP, kind=kind,
            extra={"service": service, "creator_id": cid, "post_id": pid},
        )

    def files(self, work: WorkItem) -> None:
        service = work.extra["service"]
        cid = work.extra["creator_id"]
        pid = work.extra["post_id"]
        post = self._fetch_post(service, cid, pid)

        if post.get("title") and (not work.title or work.title.startswith(f"{service} post")):
            work.title = post["title"]
        author, base = self._page_meta(service, cid, pid)
        if author and (not work.author or work.author == cid):
            work.author = author

        files: list[FileItem] = []
        entries: list[dict] = []
        for entry in [post.get("file") or {}] + list(post.get("attachments") or []) + \
                list(post.get("videos") or []):
            if isinstance(entry, dict) and entry.get("path"):
                entries.append(entry)

        for entry in entries:
            files.append(self._make_item(entry, base))

        # 去重（同 url 只保留一次）
        seen: set[str] = set()
        unique: list[FileItem] = []
        for item in files:
            if item.url not in seen:
                seen.add(item.url)
                unique.append(item)

        if not unique:
            raise ExtractError("该帖子没有可下载的文件（可能为纯文本或嵌入第三方链接）")
        work.files = unique

        # 顺手补封面
        if not work.thumbnail_url and unique and not unique[0].is_zip:
            work.thumbnail_url = unique[0].url

    def _make_item(self, entry: dict, base: str) -> FileItem:
        path = str(entry.get("path") or "")
        name = entry.get("name") or unquote(path.rsplit("/", 1)[-1]) or "file"
        url = self._build_url(base, path)
        return self.make_file(url, name, {"Referer": f"{_BASE}/"})

registry.register(PawchiveExtractor())
