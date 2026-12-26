"""Pixiv 提取器（AJAX JSON API）.

实现思路:
- 单作品: /ajax/illust/{id} 取元数据；多图作品通过 /ajax/illust/{id}/pages
  拿到全部 p0..pN 原图 URL；动图(ugoira)通过 /ajax/illust/{id}/ugoira_meta
  拿到帧压缩包地址（可选 ffmpeg 转 mp4）。
- 作者批量: /ajax/user/{uid}/profile/all 列出全部作品 ID，逐个按需解析。
- 下载原图需要 Referer: https://www.pixiv.net/ ；R-18 / 受限作品需要
  登录后的 PHPSESSID Cookie。
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import unquote

from ..logbus import get_logger
from ..models import ENGINE_HTTP, SITE_LABELS, Site, WorkItem
from . import registry
from .base import BaseExtractor, ExtractError, guess_extension

log = get_logger("aurora.extractor.pixiv")

_AJAX = "https://www.pixiv.net/ajax"
_REFERER = "https://www.pixiv.net/"


class PixivExtractor(BaseExtractor):
    site = Site.PIXIV
    label = SITE_LABELS[Site.PIXIV]
    patterns = [
        re.compile(r"pixiv\.net/(?:en/)?artworks/(?P<id>\d+)"),
        re.compile(r"pixiv\.net/member_illust\.php\?(?:.*&)?illust_id=(?P<id>\d+)"),
        re.compile(r"pixiv\.net/(?:en/)?users/(?P<uid>\d+)(?:/(?:artworks|illustrations|manga))?/?(?:[?#].*)?$"),
    ]

    def domain_hint(self) -> str:
        return "www.pixiv.net"

    def _api_headers(self) -> dict[str, str]:
        return {"Referer": _REFERER, "Accept": "application/json"}

    # ------------------------------------------------------------------
    def resolve(self, url: str) -> list[WorkItem]:
        m = self.patterns[0].search(url) or self.patterns[1].search(url)
        if m:
            return [self._resolve_single(m.group("id"))]
        m = self.patterns[2].search(url)
        if m:
            return self._resolve_user(m.group("uid"))
        raise ExtractError("无法识别的 Pixiv 链接")

    # ------------------------------------------------------------------
    def _resolve_single(self, illust_id: str) -> WorkItem:
        body = self._illust_body(illust_id)
        work = WorkItem(
            site=self.site, work_id=illust_id,
            page_url=f"https://www.pixiv.net/artworks/{illust_id}",
            title=body.get("title") or f"作品 {illust_id}",
            author=body.get("userName") or "",
            author_id=str(body.get("userId") or ""),
            thumbnail_url=(body.get("urls") or {}).get("small") or "",
            engine=ENGINE_HTTP,
            kind="ugoira" if body.get("illustType") == 2 else "image",
        )
        self._check_restrict(body, work)
        return work

    def _check_restrict(self, body: dict, work: WorkItem) -> None:
        if body.get("xRestrict") or body.get("isR18"):
            from .. import cookies as cookie_store
            if not cookie_store.get_cookie_dict(self.site):
                work.extra["warning"] = "该作品为 R-18 内容，需在设置中配置 Pixiv Cookie 才能下载原图"

    def _illust_body(self, illust_id: str) -> dict:
        data = self.get_json(f"{_AJAX}/illust/{illust_id}", self._api_headers())
        if data.get("error"):
            raise ExtractError(f"Pixiv 接口错误: {data.get('message') or '未知错误'}")
        return data.get("body") or {}

    # ------------------------------------------------------------------
    def _resolve_user(self, uid: str) -> list[WorkItem]:
        from ..config import ConfigStore
        limit = max(1, int(ConfigStore.get().batch_limit))

        author = uid
        try:
            user = self.get_json(f"{_AJAX}/user/{uid}", self._api_headers())
            author = (user.get("body") or {}).get("name") or uid
        except ExtractError:
            pass

        data = self.get_json(f"{_AJAX}/user/{uid}/profile/all", self._api_headers())
        body = data.get("body") or {}
        ids: list[str] = []
        for key in ("illusts", "manga"):
            section = body.get(key) or {}
            if isinstance(section, dict):
                ids.extend(str(i) for i in section.keys())
        ids = sorted(set(ids), key=lambda x: int(x), reverse=True)[:limit]
        if not ids:
            raise ExtractError("该画师页面上没有找到公开作品（可能为空或需要登录）")
        if len(ids) >= limit:
            log.info("Pixiv: 已达批量上限 %d 个作品", limit)
        return [
            WorkItem(site=self.site, work_id=i,
                     page_url=f"https://www.pixiv.net/artworks/{i}",
                     title=f"作品 {i}", author=author, author_id=uid,
                     engine=ENGINE_HTTP, kind="image")
            for i in ids
        ]

    # ------------------------------------------------------------------
    def files(self, work: WorkItem) -> None:
        # 批量场景占位标题：下载前补全元数据
        if not work.title or work.title == f"作品 {work.work_id}":
            try:
                body = self._illust_body(work.work_id)
                work.title = body.get("title") or work.title
                work.author = body.get("userName") or work.author
                work.author_id = str(body.get("userId") or work.author_id)
                work.thumbnail_url = (body.get("urls") or {}).get("small") or work.thumbnail_url
                work.kind = "ugoira" if body.get("illustType") == 2 else "image"
            except ExtractError as exc:
                log.warning("Pixiv 元数据获取失败(%s): %s", work.work_id, exc)

        headers = {"Referer": _REFERER}

        if work.kind == "ugoira":
            meta = self.get_json(f"{_AJAX}/illust/{work.work_id}/ugoira_meta", self._api_headers())
            body = meta.get("body") or {}
            src = body.get("originalSrc") or body.get("src")
            if not src:
                raise ExtractError("Pixiv 动图元数据异常，未找到压缩包地址")
            work.extra["ugoira_meta"] = body
            work.files = [self.make_file(src, f"{work.work_id}_ugoira.zip", headers)]
            return

        pages = self.get_json(f"{_AJAX}/illust/{work.work_id}/pages", self._api_headers())
        body = pages.get("body") or []
        files = []
        for idx, page in enumerate(body):
            original = (page.get("urls") or {}).get("original") or ""
            if not original:
                continue
            base = unquote(original.rsplit("/", 1)[-1])
            if not base or base == original:
                base = f"{work.work_id}_p{idx}.{guess_extension(original, 'jpg')}"
            files.append(self.make_file(original, base, headers))
        if not files:
            raise ExtractError("未能获取图片地址（可能需要登录 Cookie 或作品已被删除）")
        work.files = files


def try_convert_ugoira(work: WorkItem, work_dir: Path) -> str | None:
    """将已下载的 ugoira 压缩包转换为 mp4（需要 ffmpeg，可选功能）.

    返回输出文件路径；任何失败都返回 None（不影响下载结果）。
    """
    meta = work.extra.get("ugoira_meta")
    ffmpeg = shutil.which("ffmpeg")
    if not meta or not ffmpeg:
        return None
    zips = list(work_dir.glob(f"{work.work_id}*ugoira*.zip"))
    if not zips:
        return None
    frames = meta.get("frames") or []
    if not frames:
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="ugoira_", dir=str(work_dir)) as tmp:
            tmp_path = Path(tmp)
            with zipfile.ZipFile(zips[0]) as zf:
                zf.extractall(tmp_path)
            list_file = tmp_path / "concat.txt"
            lines = []
            for frame in frames:
                name = str(frame.get("file") or "")
                delay = float(frame.get("delay") or 50) / 1000.0
                if name and (tmp_path / name).is_file():
                    lines.append(f"file '{name}'")
                    lines.append(f"duration {delay:.4f}")
            if not lines:
                return None
            last = str(frames[-1].get("file") or "")
            if last:
                lines.append(f"file '{last}'")  # concat 需要最后一帧重复一次
            list_file.write_text("\n".join(lines), encoding="utf-8")

            out = work_dir / f"{work.work_id}_ugoira.mp4"
            result = subprocess.run(
                [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                 "-i", str(list_file), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", str(out)],
                capture_output=True, timeout=600,
            )
            if result.returncode == 0 and out.is_file():
                log.info("ugoira 已转换为 mp4: %s", out.name)
                return str(out)
            log.warning("ugoira 转 mp4 失败: %s", result.stderr.decode("utf-8", "ignore")[:200])
    except Exception as exc:  # 转换失败不影响源 zip
        log.warning("ugoira 转 mp4 异常: %s", exc)
    return None


registry.register(PixivExtractor())
