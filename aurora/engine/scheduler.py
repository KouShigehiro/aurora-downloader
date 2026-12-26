"""任务调度器：下载队列、全局并发控制、暂停 / 恢复 / 重试 / 取消.

- 任务级并发（默认 3，可在设置页调整，上限 8）
- 每个任务内文件串行下载，失败按配置重试并支持断点续传
- 所有进度更新通过 on_update 回调节流上报（供 UI 桥接层转发）
"""
from __future__ import annotations

import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from .. import organizer
from ..config import ConfigStore
from ..logbus import get_logger
from ..models import (
    ENGINE_GALLERYDL,
    ENGINE_HTTP,
    ENGINE_YTDLP,
    DownloadTask,
    TaskStatus,
)
from .downloader import (
    DownloadCancelled,
    DownloadError,
    DownloadPaused,
    FileDownloader,
)

log = get_logger("aurora.scheduler")

MAX_WORKERS = 8              # 执行器上限（全局并发上限亦为 8）
PROGRESS_NOTIFY_INTERVAL = 0.12
PROBE_SIZE_LIMIT = 60        # 文件数超过该值时跳过 HEAD 探测


class Scheduler:
    """全局下载调度器（线程安全）."""

    def __init__(self, on_update: Callable[[DownloadTask], None]) -> None:
        self._on_update = on_update
        self._lock = threading.RLock()
        self._tasks: dict[str, DownloadTask] = {}
        self._queue: deque[str] = deque()
        self._active: set[str] = set()
        self._executor = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="aurora-dl")
        self._last_notify: dict[str, float] = {}

    # ------------------------------------------------------------------
    # 任务生命周期
    # ------------------------------------------------------------------

    def enqueue(self, task: DownloadTask) -> None:
        with self._lock:
            self._tasks[task.task_id] = task
            task.status = TaskStatus.PENDING
            task.error = ""
            self._queue.append(task.task_id)
        log.info("[%s] 加入队列: %s", task.site, task.title)
        self._notify(task, force=True)
        self._pump()

    def pause(self, task_id: str) -> None:
        task = self._get(task_id)
        if not task:
            return
        task.pause_event.set()
        if task.status in (TaskStatus.PENDING, TaskStatus.RESOLVING):
            # 尚未开始：直接从队列中挂起
            with self._lock:
                try:
                    self._queue.remove(task_id)
                except ValueError:
                    pass
            task.status = TaskStatus.PAUSED
            self._notify(task, force=True)

    def resume(self, task_id: str) -> None:
        task = self._get(task_id)
        if not task:
            return
        task.pause_event.clear()
        task.cancel_event.clear()
        if task.status in (TaskStatus.PAUSED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            with self._lock:
                if task_id not in self._active and task_id not in self._queue:
                    task.status = TaskStatus.PENDING
                    self._queue.append(task_id)
            self._notify(task, force=True)
            self._pump()

    def retry(self, task_id: str) -> None:
        """重试失败任务（已完成的文件自动跳过，未完成部分断点续传）."""
        task = self._get(task_id)
        if not task:
            return
        task.pause_event.clear()
        task.cancel_event.clear()
        with self._lock:
            if task_id in self._active:
                return
            if task_id in self._queue:
                self._queue.remove(task_id)
            task.status = TaskStatus.PENDING
            task.error = ""
            self._queue.append(task_id)
        self._notify(task, force=True)
        self._pump()

    def cancel(self, task_id: str) -> None:
        task = self._get(task_id)
        if not task:
            return
        task.cancel_event.set()
        with self._lock:
            try:
                self._queue.remove(task_id)
            except ValueError:
                pass
            removed_from_queue = task_id not in self._active
        if removed_from_queue:
            task.status = TaskStatus.CANCELLED
            self._notify(task, force=True)

    def remove(self, task_id: str) -> None:
        self.cancel(task_id)
        with self._lock:
            self._tasks.pop(task_id, None)
            self._last_notify.pop(task_id, None)

    def get(self, task_id: str) -> DownloadTask | None:
        with self._lock:
            return self._tasks.get(task_id)

    def all_tasks(self) -> list[DownloadTask]:
        with self._lock:
            return list(self._tasks.values())

    # ------------------------------------------------------------------
    # 调度
    # ------------------------------------------------------------------

    def _pump(self) -> None:
        cfg = ConfigStore.get()
        while True:
            with self._lock:
                if len(self._active) >= max(1, min(MAX_WORKERS, cfg.max_concurrency)):
                    return
                if not self._queue:
                    return
                task_id = self._queue.popleft()
                task = self._tasks.get(task_id)
                if task is None:
                    continue
                if task.cancel_event.is_set() or task.pause_event.is_set():
                    continue
                self._active.add(task_id)
            self._executor.submit(self._run_guard, task_id)

    def _run_guard(self, task_id: str) -> None:
        task = self._get(task_id)
        if task is None:
            with self._lock:
                self._active.discard(task_id)
            return
        try:
            self._run_task(task)
        except DownloadPaused:
            # 理论上已在 _run_task 内部处理，此处兜底
            task.status = TaskStatus.PAUSED
            task.speed = 0.0
            self._notify(task, force=True)
        except DownloadCancelled:
            task.status = TaskStatus.CANCELLED
            task.speed = 0.0
            self._notify(task, force=True)
        except Exception as exc:  # 调度器自身兜底，绝不让线程崩溃
            log.exception("任务执行异常: %s", exc)
            task.status = TaskStatus.FAILED
            task.error = f"内部错误: {exc}"
            self._notify(task, force=True)
        finally:
            with self._lock:
                self._active.discard(task_id)
            self._pump()

    # ------------------------------------------------------------------
    # 单任务执行
    # ------------------------------------------------------------------

    def _run_task(self, task: DownloadTask) -> None:
        from ..extractors import registry  # 延迟导入避免循环依赖

        try:
            if task.cancel_event.is_set():
                raise DownloadCancelled()

            # 1. 解析文件列表（预览阶段只解析作品，文件在此惰性获取）
            if task.work.engine == ENGINE_HTTP and not task.work.files:
                task.status = TaskStatus.RESOLVING
                self._notify(task, force=True)
                extractor = registry.get_extractor_for_site(task.site)
                if extractor is None:
                    raise DownloadError(f"不支持的站点: {task.site}")
                extractor.files(task.work)

            if task.cancel_event.is_set():
                raise DownloadCancelled()

            # 2. 执行下载（统一先确定保存目录，供各引擎使用）
            task.status = TaskStatus.DOWNLOADING
            task.reset_stats()
            self._work_dir(task)
            self._notify(task, force=True)

            if task.work.engine == ENGINE_YTDLP:
                from ..extractors import youtube
                youtube.download_work(task, self._progress_hook(task))
            elif task.work.engine == ENGINE_GALLERYDL:
                from ..extractors import patreon
                patreon.download_work(task, self._progress_hook(task))
            else:
                self._download_http(task)

            task.files_done = max(task.files_done, task.files_total)
            task.speed = 0.0
            task.eta = 0.0
            task.status = TaskStatus.DONE
            log.info("[%s] 完成: %s", task.site, task.title)

        except DownloadPaused:
            task.status = TaskStatus.PAUSED
            task.speed = 0.0
            log.info("[%s] 已暂停: %s", task.site, task.title)
        except DownloadCancelled:
            task.status = TaskStatus.CANCELLED
            task.speed = 0.0
            log.info("[%s] 已取消: %s", task.site, task.title)
        except Exception as exc:  # noqa: BLE001  # DownloadError 亦在此转换
            task.status = TaskStatus.FAILED
            task.error = str(exc) or exc.__class__.__name__
            task.speed = 0.0
            log.error("[%s] 失败: %s — %s", task.site, task.title, task.error)
        finally:
            self._notify(task, force=True)

    def _download_http(self, task: DownloadTask) -> None:
        """自定义 HTTP 引擎：探测大小 → 逐文件下载."""
        cfg = ConfigStore.get()
        files = task.work.files
        if not files:
            raise DownloadError("作品没有可下载的文件（可能全部内容需要登录后可见）")

        downloader = FileDownloader(cfg, self._cookies_for(task.site))
        try:
            # 已完成的文件重新计数（重试场景）
            done_files = [f for f in files if f.done]
            base_bytes = sum(f.size for f in done_files)

            # HEAD 探测文件大小（少量文件时）
            if len(files) <= PROBE_SIZE_LIMIT:
                with ThreadPoolExecutor(max_workers=min(8, len(files))) as pool:
                    sizes = list(pool.map(downloader.probe_size, files))
                for f, s in zip(files, sizes):
                    if s > 0:
                        f.size = s
            total_bytes = sum(f.size for f in files)
            task.set_total(len(files), total_bytes)
            task.set_progress(len(done_files), base_bytes)
            self._notify(task, force=True)

            work_dir = self._work_dir(task)

            for index, file in enumerate(files):
                if file.done:
                    continue
                if task.cancel_event.is_set():
                    raise DownloadCancelled()
                if task.pause_event.is_set():
                    raise DownloadPaused()

                name = organizer.build_filename(cfg, index, file.filename)
                dest = organizer.unique_path(work_dir / name)

                def on_file_progress(file_bytes: int, file_total: int, speed: float, _file=file):
                    if task.cancel_event.is_set():
                        raise DownloadCancelled()
                    if task.pause_event.is_set():
                        raise DownloadPaused()
                    base = sum(f.size for f in files if f.done and f is not _file)
                    bytes_done = base + file_bytes
                    total = task.bytes_total or 0
                    eta = (total - bytes_done) / speed if (speed > 0 and total > bytes_done) else -1.0
                    done_count = sum(1 for f in files if f.done)
                    task.set_progress(done_count, bytes_done, speed if speed > 0 else None, eta)

                written = downloader.download_file(file, dest, task, on_file_progress)
                file.done = True
                if written > 0:
                    file.size = written
                    # 无探测结果时动态累加总量，保证进度条可前进
                    if task.bytes_total <= 0:
                        task.bytes_total = sum(f.size for f in files)
                done_count = sum(1 for f in files if f.done)
                done_bytes = sum(f.size for f in files if f.done)
                task.set_progress(done_count, done_bytes, 0.0, 0.0)
                self._notify(task)
        finally:
            downloader.close()

    # ------------------------------------------------------------------
    # 回调与通知
    # ------------------------------------------------------------------

    def _progress_hook(self, task: DownloadTask):
        """供 yt-dlp / gallery-dl 引擎使用的进度回调."""

        def hook(files_done: int, files_total: int, bytes_done: int, bytes_total: int,
                 speed: float, eta: float) -> None:
            if task.cancel_event.is_set():
                raise DownloadCancelled()
            if task.pause_event.is_set():
                raise DownloadPaused()
            task.set_total(files_total, bytes_total)
            task.set_progress(files_done, bytes_done, speed if speed > 0 else None, eta)
            self._notify(task)

        return hook

    def _notify(self, task: DownloadTask, force: bool = False) -> None:
        now = time.monotonic()
        if not force:
            last = self._last_notify.get(task.task_id, 0.0)
            if now - last < PROGRESS_NOTIFY_INTERVAL:
                return
        self._last_notify[task.task_id] = now
        try:
            self._on_update(task)
        except Exception:
            pass

    def _cookies_for(self, site: str) -> dict[str, str]:
        from .. import cookies as cookie_store
        return cookie_store.get_cookie_dict(site)

    def _work_dir(self, task: DownloadTask) -> Path:
        """惰性计算并缓存任务的保存目录."""
        if not task.save_dir:
            cfg = ConfigStore.get()
            task.save_dir = str(organizer.build_work_dir(
                cfg, task.work.site, task.work.author, task.work.work_id, task.work.title))
        return Path(task.save_dir)

    def _get(self, task_id: str) -> DownloadTask | None:
        with self._lock:
            return self._tasks.get(task_id)

    def shutdown(self) -> None:
        for task in self.all_tasks():
            task.cancel_event.set()
        self._executor.shutdown(wait=False, cancel_futures=True)
