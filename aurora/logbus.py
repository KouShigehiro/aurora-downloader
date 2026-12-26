"""日志总线：logging → 内存环形缓冲 + 订阅回调（供 UI 实时显示）."""
from __future__ import annotations

import logging
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler

from .config import logs_dir


@dataclass
class LogEntry:
    time: str
    level: str
    name: str
    message: str


class LogBus:
    """线程安全的事件总线：UI 通过 subscribe 注册回调接收新日志."""

    def __init__(self, capacity: int = 4000) -> None:
        self._buffer: deque[LogEntry] = deque(maxlen=capacity)
        self._subscribers: list = []
        self._lock = threading.Lock()

    def append(self, entry: LogEntry) -> None:
        with self._lock:
            self._buffer.append(entry)
            subs = list(self._subscribers)
        for fn in subs:
            try:
                fn(entry)
            except Exception:  # 订阅者异常不影响日志系统
                pass

    def history(self) -> list[LogEntry]:
        with self._lock:
            return list(self._buffer)

    def subscribe(self, fn) -> None:
        with self._lock:
            self._subscribers.append(fn)

    def unsubscribe(self, fn) -> None:
        with self._lock:
            if fn in self._subscribers:
                self._subscribers.remove(fn)


bus = LogBus()


class _BusHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            entry = LogEntry(
                time=time.strftime("%H:%M:%S", time.localtime(record.created)),
                level=record.levelname,
                name=record.name,
                message=self.format(record),
            )
            bus.append(entry)
        except Exception:
            pass


_configured = False


def setup_logging(level: int = logging.INFO) -> None:
    """配置根日志：滚动文件 + UI 总线；压噪第三方库日志."""
    global _configured
    if _configured:
        return
    _configured = True

    root = logging.getLogger()
    root.setLevel(level)

    fmt = logging.Formatter("%(message)s")
    file_fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    file_handler = RotatingFileHandler(
        logs_dir() / "aurora.log", maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(file_fmt)
    file_handler.setLevel(logging.DEBUG)
    root.addHandler(file_handler)

    bus_handler = _BusHandler()
    bus_handler.setFormatter(fmt)
    bus_handler.setLevel(logging.DEBUG)
    root.addHandler(bus_handler)

    # 控制台（调试用）；windowed 冻结环境无 stderr，跳过以免逐条日志报错
    if sys.stderr is not None:
        console = logging.StreamHandler()
        console.setFormatter(file_fmt)
        console.setLevel(logging.INFO)
        root.addHandler(console)

    for noisy in ("httpx", "httpcore", "urllib3", "requests", "asyncio", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str = "aurora") -> logging.Logger:
    return logging.getLogger(name)
