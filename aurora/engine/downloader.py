"""HTTP 分块下载器：断点续传(.part + Range)、指数退避重试、实时测速.

支持暂停 / 取消（协作式事件），速度使用指数移动平均 (EMA) 计算，
剩余时间 (ETA) 基于当前文件估算。
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

import httpx

from ..config import AppConfig
from ..logbus import get_logger
from ..models import FileItem

log = get_logger("aurora.downloader")

CHUNK_SIZE = 256 * 1024          # 256KB 分块
PROGRESS_INTERVAL = 0.25         # 进度回调节流（秒）
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class DownloadError(Exception):
    """下载失败（含 HTTP 状态错误）."""


# 控制流异常继承 BaseException：确保能穿透 yt-dlp / gallery-dl 的
# 内部 except Exception 处理（与 asyncio.CancelledError 同理）。
class DownloadCancelled(BaseException):
    """任务被取消."""


class DownloadPaused(BaseException):
    """任务被暂停."""


class SpeedMeter:
    """EMA 测速与 ETA 估算."""

    def __init__(self, alpha: float = 0.3) -> None:
        self._alpha = alpha
        self._last_time = time.monotonic()
        self._last_bytes = 0
        self.speed = 0.0

    def update(self, total_bytes: int) -> float:
        now = time.monotonic()
        dt = now - self._last_time
        if dt >= 0.25:
            inst = (total_bytes - self._last_bytes) / dt
            self.speed = inst if self.speed <= 0 else self._alpha * inst + (1 - self._alpha) * self.speed
            self._last_time = now
            self._last_bytes = total_bytes
        return self.speed

    def reset(self) -> None:
        self._last_time = time.monotonic()
        self._last_bytes = 0
        self.speed = 0.0

    def eta(self, remaining: int) -> float:
        if self.speed <= 1:
            return -1.0
        return remaining / self.speed


def build_client(cfg: AppConfig, cookies: dict[str, str] | None = None,
                 timeout: float = 30.0) -> httpx.Client:
    """创建带代理 / Cookie 的 httpx 客户端."""
    kwargs: dict = {
        "timeout": httpx.Timeout(timeout, connect=15.0),
        "follow_redirects": True,
        "headers": {"User-Agent": DEFAULT_UA},
    }
    if cookies:
        kwargs["cookies"] = cookies
    if cfg.proxy.strip():
        kwargs["proxy"] = cfg.proxy.strip()
    return httpx.Client(**kwargs)


class FileDownloader:
    """面向单个任务的顺序文件下载器."""

    def __init__(self, cfg: AppConfig, cookies: dict[str, str] | None = None) -> None:
        self.cfg = cfg
        self.client = build_client(cfg, cookies, timeout=60.0)
        self.meter = SpeedMeter()

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    def download_file(
        self,
        file: FileItem,
        dest: Path,
        task=None,
        on_progress: Callable[[int, int, float], None] | None = None,
    ) -> int:
        """下载单个文件到 dest（已含最终文件名），返回文件字节数.

        支持断点续传：dest.part 存在时使用 Range 续传。
        on_progress(done_bytes_total_for_file, total_bytes_or_0, speed)
        """
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")

        # 已完整下载过的文件直接跳过（重试场景）
        if dest.exists() and dest.stat().st_size > 0 and not part.exists():
            size = dest.stat().st_size
            if on_progress:
                on_progress(size, size, 0.0)
            log.info("文件已存在，跳过: %s", dest.name)
            return size

        attempts = max(1, int(self.cfg.retries))
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                return self._attempt(file, dest, part, task, on_progress)
            except (DownloadCancelled, DownloadPaused):
                raise
            except (httpx.HTTPError, DownloadError, OSError) as exc:
                last_error = exc
                if attempt < attempts:
                    delay = self.cfg.retry_backoff * (2 ** (attempt - 1))
                    log.warning("下载失败(%d/%d) %s: %s；%.1fs 后重试",
                                attempt, attempts, dest.name, exc, delay)
                    self._sleep_interruptible(delay, task)
        raise DownloadError(str(last_error) if last_error else "未知错误")

    # ------------------------------------------------------------------
    def _attempt(self, file: FileItem, dest: Path, part: Path, task,
                 on_progress: Callable[[int, int, float], None] | None) -> int:
        offset = part.stat().st_size if part.exists() else 0
        headers = dict(file.headers)
        if offset > 0:
            headers["Range"] = f"bytes={offset}-"

        mode = "ab" if offset > 0 else "wb"
        self.meter.reset()

        try:
            with self.client.stream("GET", file.url, headers=headers) as resp:
                if resp.status_code in (401, 403):
                    raise DownloadError(
                        f"HTTP {resp.status_code}：无访问权限。该内容需要登录，"
                        f"请在「设置 → 登录凭证」中配置 {file.headers.get('X-Aurora-Site', '对应站点')} 的 Cookie")
                if resp.status_code == 416 and offset > 0:
                    # Range 越界：part 已完整，直接改名
                    part.replace(dest)
                    return dest.stat().st_size
                if resp.status_code not in (200, 206):
                    raise DownloadError(f"HTTP {resp.status_code} {file.url}")

                resumed = resp.status_code == 206
                if not resumed:
                    offset = 0
                    mode = "wb"
                length = int(resp.headers.get("Content-Length") or 0)
                total = offset + length if length else 0

                written = offset
                last_report = 0.0
                with open(part, mode) as fh:
                    for chunk in resp.iter_bytes(CHUNK_SIZE):
                        self._check_control(task)
                        if not chunk:
                            continue
                        fh.write(chunk)
                        written += len(chunk)
                        speed = self.meter.update(written)
                        now = time.monotonic()
                        if on_progress and (now - last_report >= PROGRESS_INTERVAL or written == total):
                            on_progress(written, total, speed)
                            last_report = now

                part.replace(dest)
                if on_progress:
                    on_progress(written, total or written, self.meter.speed)
                return written
        except httpx.HTTPError as exc:
            # 网络中断：保留 .part 供下次续传
            raise DownloadError(f"网络错误: {exc}") from exc

    def _check_control(self, task) -> None:
        if task is None:
            return
        if task.cancel_event.is_set():
            raise DownloadCancelled()
        if task.pause_event.is_set():
            raise DownloadPaused()

    def _sleep_interruptible(self, seconds: float, task) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self._check_control(task)
            time.sleep(0.2)

    # ------------------------------------------------------------------
    def probe_size(self, file: FileItem) -> int:
        """HEAD 探测文件大小（失败返回 0）."""
        try:
            resp = self.client.head(file.url, headers=dict(file.headers))
            if resp.status_code in (200, 206):
                return int(resp.headers.get("Content-Length") or 0)
        except httpx.HTTPError:
            pass
        return 0
