"""缩略图异步缓存：后台下载卡片封面图，落盘缓存后通过信号通知 QML.

- 与 UI 线程解耦：QML 调 get() 立即返回（未就绪返回空串），下载完成后
  ready(url, path) 信号（跨线程自动排队到主线程）驱动 Image 源更新。
- 请求带 UA/Referer（pixiv.pximg.net / fanbox 封面有防盗链），可选携带站点 Cookie。
- 缓存位置: %APPDATA%/AuroraDL/cache/thumbs/{sha1(url)}.{ext}
"""
from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QObject, Signal, Slot

from . import cookies as cookie_store
from .config import ConfigStore, thumbs_cache_dir
from .engine.downloader import DEFAULT_UA, build_client
from .logbus import get_logger

log = get_logger("aurora.thumbs")

MAX_THUMB_BYTES = 10 * 1024 * 1024     # 超过 10MB 的图片不缓存
_EXT_BY_CONTENT_TYPE = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/avif": ".avif",
    "image/bmp": ".bmp",
}
_REFERERS = (
    ("pximg.net", "https://www.pixiv.net/"),
    ("fanbox.cc", "https://fanbox.cc/"),
    ("pawchive.pw", "https://pawchive.pw/"),
    ("furaffinity.net", "https://www.furaffinity.net/"),
    ("facdn.net", "https://www.furaffinity.net/"),
    ("patreonusercontent.com", "https://www.patreon.com/"),
    ("patreon.com", "https://www.patreon.com/"),
    ("ytimg.com", "https://www.youtube.com/"),
)


class ThumbnailCache(QObject):
    """QML 侧调 Thumbnails.get(url, site)，就绪后经 ready 信号回填."""

    ready = Signal(str, str)   # (url, file:// URL；失败为空串)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._dir = thumbs_cache_dir()
        self._done: dict[str, str] = {}          # url -> file:// URL（"" 表示确定失败）
        self._inflight: set[str] = set()
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="aurora-thumb")

    # ------------------------------------------------------------------
    @Slot(str, str, result=str)
    def get(self, url: str, site: str = "") -> str:
        """返回缓存的 file:// URL；未就绪时后台下载并返回空串."""
        url = (url or "").strip()
        if not url.startswith("http"):
            return ""
        if url in self._done:
            return self._done[url]
        if url in self._inflight:
            return ""
        self._inflight.add(url)
        self._pool.submit(self._fetch, url, site)
        return ""

    @Slot(result=str)
    def cacheDir(self) -> str:
        return str(self._dir)

    # ------------------------------------------------------------------
    def _fetch(self, url: str, site: str) -> None:
        path = ""
        try:
            headers = {"User-Agent": DEFAULT_UA, "Accept": "image/*,*/*;q=0.8"}
            referer = self._referer_for(url)
            if referer:
                headers["Referer"] = referer
            cookies = cookie_store.get_cookie_dict(site) if site else None
            cfg = ConfigStore.get()
            with build_client(cfg, cookies, timeout=25.0) as client:
                resp = client.get(url, headers=headers)
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}")
                length = int(resp.headers.get("Content-Length") or 0)
                if length > MAX_THUMB_BYTES:
                    raise RuntimeError(f"图片过大({length}B)")
                data = resp.content[:MAX_THUMB_BYTES]
                if not data:
                    raise RuntimeError("空响应")
                ext = _EXT_BY_CONTENT_TYPE.get(
                    (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower(), "")
                if not ext:
                    ext = self._ext_from_url(url)
                digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:24]
                dest = self._dir / f"{digest}{ext}"
                if not dest.is_file() or dest.stat().st_size == 0:
                    tmp = dest.with_suffix(dest.suffix + ".tmp")
                    tmp.write_bytes(data)
                    tmp.replace(dest)
                path = dest.as_uri()   # file:// URL：QML Image 不识别 Windows 反斜杠路径（会报协议 "c" 未知）
        except Exception as exc:  # noqa: BLE001 缩略图失败不影响主流程
            log.debug("缩略图失败 %s: %s", url, exc)
        self._done[url] = path
        self._inflight.discard(url)
        self.ready.emit(url, path)

    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        """退出时停止后台线程池（不等待进行中的任务）."""
        try:
            self._pool.shutdown(wait=False, cancel_futures=True)
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _referer_for(url: str) -> str:
        host = (urlparse(url).hostname or "").lower()
        for needle, referer in _REFERERS:
            if host.endswith(needle) or needle in host:
                return referer
        return f"{urlparse(url).scheme}://{urlparse(url).netloc}/"

    @staticmethod
    def _ext_from_url(url: str) -> str:
        suffix = Path(urlparse(url).path).suffix.lower()
        if suffix in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp"):
            return ".jpg" if suffix == ".jpeg" else suffix
        return ".jpg"
