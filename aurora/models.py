"""任务与作品数据模型（线程安全的状态容器）."""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Site(str, Enum):
    PIXIV = "pixiv"
    FANBOX = "fanbox"
    FURAFFINITY = "furaffinity"
    PATREON = "patreon"
    PAWCHIVE = "pawchive"
    YOUTUBE = "youtube"


SITE_LABELS: dict[str, str] = {
    Site.PIXIV: "Pixiv",
    Site.FANBOX: "FanBox",
    Site.FURAFFINITY: "FurAffinity",
    Site.PATREON: "Patreon",
    Site.PAWCHIVE: "Pawchive",
    Site.YOUTUBE: "YouTube",
}

SITE_COLORS: dict[str, str] = {
    "#pixiv": "#0096FA",
    "#fanbox": "#E6455A",
    "#furaffinity": "#FF8A00",
    "#patreon": "#F96854",
    "#pawchive": "#9B6EF3",
    "#youtube": "#FF0033",
}


class TaskStatus(str, Enum):
    PENDING = "pending"        # 已入队等待
    RESOLVING = "resolving"    # 正在解析作品文件列表
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


STATUS_TEXT: dict[str, str] = {
    TaskStatus.PENDING: "排队中",
    TaskStatus.RESOLVING: "解析中",
    TaskStatus.DOWNLOADING: "下载中",
    TaskStatus.PAUSED: "已暂停",
    TaskStatus.DONE: "已完成",
    TaskStatus.FAILED: "失败",
    TaskStatus.CANCELLED: "已取消",
}

# 下载引擎类型
ENGINE_HTTP = "http"            # 自定义 httpx 引擎（pixiv/fanbox/fa/pawchive）
ENGINE_YTDLP = "ytdlp"          # yt-dlp（YouTube）
ENGINE_GALLERYDL = "gallerydl"  # gallery-dl（Patreon）


@dataclass
class FileItem:
    """作品内的单个可下载文件."""

    url: str
    filename: str
    size: int = 0                       # 已知字节数，0 表示未知
    headers: dict[str, str] = field(default_factory=dict)   # 附加请求头 (Referer 等)
    done: bool = False

    @property
    def is_zip(self) -> bool:
        return self.filename.lower().endswith((".zip", ".7z", ".rar"))


@dataclass
class WorkItem:
    """一个作品（单图 / 多图 / 压缩包 / 视频）."""

    site: str
    work_id: str
    page_url: str = ""
    title: str = ""
    author: str = ""
    author_id: str = ""
    thumbnail_url: str = ""
    engine: str = ENGINE_HTTP
    kind: str = "image"                 # image / video / zip / mixed
    files: list[FileItem] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def display_title(self) -> str:
        return self.title.strip() or f"作品 {self.work_id}"


@dataclass
class DownloadTask:
    """一个下载任务 = 一个作品（或一个视频）."""

    work: WorkItem
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = TaskStatus.PENDING
    created_at: float = field(default_factory=time.time)
    error: str = ""
    save_dir: str = ""

    # 进度统计
    files_done: int = 0
    files_total: int = 0
    bytes_done: int = 0
    bytes_total: int = 0
    speed: float = 0.0                  # 字节/秒 (EMA)
    eta: float = 0.0                    # 剩余秒数

    # 控制事件（不参与序列化）
    pause_event: threading.Event = field(default_factory=threading.Event, repr=False)
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    # ---------------- 便捷属性 ----------------

    @property
    def site(self) -> str:
        return self.work.site

    @property
    def title(self) -> str:
        return self.work.display_title

    @property
    def author(self) -> str:
        return self.work.author or "未知作者"

    @property
    def progress(self) -> float:
        """0.0 - 1.0 的总进度."""
        if self.status == TaskStatus.DONE:
            return 1.0
        if self.bytes_total > 0:
            return min(1.0, self.bytes_done / self.bytes_total)
        if self.files_total > 0:
            return min(1.0, self.files_done / self.files_total)
        return 0.0

    @property
    def status_text(self) -> str:
        return STATUS_TEXT.get(self.status, self.status)

    @property
    def is_active(self) -> bool:
        return self.status in (TaskStatus.PENDING, TaskStatus.RESOLVING, TaskStatus.DOWNLOADING)

    # ---------------- 线程安全的统计更新 ----------------

    def reset_stats(self) -> None:
        with self._lock:
            self.files_done = 0
            self.bytes_done = 0
            self.speed = 0.0
            self.eta = 0.0

    def set_total(self, files_total: int, bytes_total: int) -> None:
        with self._lock:
            self.files_total = files_total
            self.bytes_total = bytes_total

    def set_progress(self, files_done: int, bytes_done: int,
                     speed: float | None = None, eta: float | None = None) -> None:
        with self._lock:
            self.files_done = files_done
            self.bytes_done = bytes_done
            if speed is not None:
                self.speed = speed
            if eta is not None and eta >= 0:
                self.eta = eta
