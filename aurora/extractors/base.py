"""站点提取器公共接口与 HTTP 辅助函数."""
from __future__ import annotations

import re
import time
from typing import Callable

import httpx

from ..config import ConfigStore
from ..logbus import get_logger
from ..models import FileItem, SITE_LABELS, WorkItem
from .. import cookies as cookie_store
from ..engine.downloader import DEFAULT_UA, build_client

log = get_logger("aurora.extractors")


class ExtractError(Exception):
    """解析阶段的用户可读错误."""


class BaseExtractor:
    """站点提取器接口.

    - matches(url): 判断 URL 是否属于本站点
    - resolve(url): 解析出作品列表（预览阶段使用，尽量轻量）
    - files(work): 惰性解析作品内文件列表，写入 work.files
    """

    site: str = ""
    label: str = ""
    patterns: list[re.Pattern] = []

    def matches(self, url: str) -> bool:
        return any(p.search(url) for p in self.patterns)

    # ------------------------------------------------------------------
    def resolve(self, url: str) -> list[WorkItem]:
        raise ExtractError(f"{self.label}: 暂不支持该链接")

    def files(self, work: WorkItem) -> None:
        work.files = []

    # ------------------------------------------------------------------
    # HTTP 辅助
    # ------------------------------------------------------------------

    def referer(self, url: str = "") -> str:
        """供图片防盗链所需的 Referer."""
        return f"https://{self.domain_hint()}/"

    def domain_hint(self) -> str:
        return ""

    def base_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "User-Agent": DEFAULT_UA,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,ja;q=0.7",
        }
        cookie_header = cookie_store.get_cookie_header(self.site)
        if cookie_header:
            headers["Cookie"] = cookie_header
        if extra:
            headers.update(extra)
        return headers

    def client(self, timeout: float = 30.0) -> httpx.Client:
        cfg = ConfigStore.get()
        return build_client(cfg, cookie_store.get_cookie_dict(self.site), timeout=timeout)

    def get(self, url: str, headers: dict[str, str] | None = None, **kwargs) -> httpx.Response:
        """GET 请求，统一错误处理（403/401 → 登录提示）."""
        with self.client() as client:
            try:
                resp = client.get(url, headers=self.base_headers(headers), **kwargs)
            except httpx.HTTPError as exc:
                raise ExtractError(f"网络请求失败: {exc}") from exc
        self._raise_for_status(resp, url)
        return resp

    def get_json(self, url: str, headers: dict[str, str] | None = None, **kwargs):
        resp = self.get(url, headers, **kwargs)
        try:
            return resp.json()
        except ValueError as exc:
            raise ExtractError(f"接口返回了非 JSON 数据（站点可能已改版或需要登录）: {url}") from exc

    def get_html(self, url: str, headers: dict[str, str] | None = None, **kwargs) -> str:
        resp = self.get(url, headers, **kwargs)
        return resp.text

    def _raise_for_status(self, resp: httpx.Response, url: str) -> None:
        if resp.status_code in (200, 206):
            return
        label = SITE_LABELS.get(self.site, self.label or self.site)
        if resp.status_code in (401, 403):
            if resp.headers.get("cf-mitigated") == "challenge" or \
                    "cloudflare" in resp.headers.get("server", "").lower():
                raise ExtractError(
                    f"{label} 返回 {resp.status_code}：请求被 Cloudflare 人机验证拦截。"
                    "请用浏览器访问该站点完成验证后，从浏览器导出完整 Cookie（含 cf_clearance），"
                    "在「设置 → 登录凭证」中配置后重试")
            raise ExtractError(
                f"{label} 返回 {resp.status_code}：内容需要登录或受保护。"
                f"请在「设置 → 登录凭证」中为 {label} 配置 Cookie 后重试")
        if resp.status_code == 404:
            raise ExtractError(f"{label} 返回 404：作品不存在、已删除或链接无效")
        if resp.status_code == 429:
            raise ExtractError(f"{label} 请求过于频繁（429），请稍后重试或调大请求间隔")
        raise ExtractError(f"{label} 请求失败：HTTP {resp.status_code}")

    # ------------------------------------------------------------------
    @staticmethod
    def make_file(url: str, filename: str, headers: dict[str, str] | None = None,
                  size: int = 0) -> FileItem:
        return FileItem(url=url, filename=filename, size=size, headers=headers or {})


def throttle(seconds: float) -> None:
    """简单限速（FurAffinity 等站点需要）."""
    if seconds > 0:
        time.sleep(seconds)


def guess_extension(url: str, default: str = "jpg") -> str:
    """从 URL 路径猜测扩展名."""
    path = url.split("?")[0].split("#")[0]
    m = re.search(r"\.([A-Za-z0-9]{2,5})$", path)
    if m:
        ext = m.group(1).lower()
        if ext in ("jpg", "jpeg", "png", "gif", "webp", "bmp", "avif", "zip", "mp4", "webm", "pdf", "psd", "clip", "7z", "rar", "txt", "mp3", "wav"):
            return ext
    return default
