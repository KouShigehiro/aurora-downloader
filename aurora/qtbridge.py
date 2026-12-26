"""Qt 桥接层：把核心引擎暴露给 QML.

- TaskListModel: 任务卡片网格的数据源（角色驱动，跨线程 upsert）
- LogModel:      日志列表数据源（订阅 logbus，主线程安全追加）
- AppBridge:     所有命令槽（解析预览/入队/暂停/重试/设置/Cookie/文件对话框）
                  以及面向 UI 的信号（taskUpdated / previewReady / toast ...）

线程模型：Scheduler 在后台线程回调 on_update → AppBridge 发 Qt 信号
（跨线程自动 Queued 到主线程）→ 模型/UI 只在主线程被修改。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QObject,
    QSortFilterProxyModel,
    Qt,
    QUrl,
    Signal,
    Slot,
)

from . import cookies as cookie_store
from .config import AppConfig, ConfigStore, cache_dir
from .engine.scheduler import Scheduler
from .logbus import LogEntry, bus, get_logger
from .models import (
    SITE_COLORS,
    SITE_LABELS,
    DownloadTask,
    Site,
    TaskStatus,
    WorkItem,
)

log = get_logger("aurora.bridge")


def _site_key(site) -> str:
    return site.value if isinstance(site, Site) else str(site)


def _status_key(status) -> str:
    return status.value if isinstance(status, TaskStatus) else str(status)


# ======================================================================
# 任务卡片模型
# ======================================================================
class TaskListModel(QAbstractListModel):
    """下载任务列表（新任务插到最前，卡片网格直接消费）."""

    TaskIdRole = Qt.UserRole + 1
    TitleRole = Qt.UserRole + 2
    AuthorRole = Qt.UserRole + 3
    SiteRole = Qt.UserRole + 4
    SiteLabelRole = Qt.UserRole + 5
    SiteColorRole = Qt.UserRole + 6
    StatusRole = Qt.UserRole + 7
    StatusTextRole = Qt.UserRole + 8
    ProgressRole = Qt.UserRole + 9
    FilesDoneRole = Qt.UserRole + 10
    FilesTotalRole = Qt.UserRole + 11
    BytesDoneRole = Qt.UserRole + 12
    BytesTotalRole = Qt.UserRole + 13
    SpeedRole = Qt.UserRole + 14
    EtaRole = Qt.UserRole + 15
    ThumbRole = Qt.UserRole + 16
    KindRole = Qt.UserRole + 17
    ErrorRole = Qt.UserRole + 18
    PageUrlRole = Qt.UserRole + 19
    SaveDirRole = Qt.UserRole + 20
    ActiveRole = Qt.UserRole + 21
    DetailRole = Qt.UserRole + 22

    _ROLES = {
        TaskIdRole: b"taskId",
        TitleRole: b"title",
        AuthorRole: b"author",
        SiteRole: b"site",
        SiteLabelRole: b"siteLabel",
        SiteColorRole: b"siteColor",
        StatusRole: b"status",
        StatusTextRole: b"statusText",
        ProgressRole: b"progress",
        FilesDoneRole: b"filesDone",
        FilesTotalRole: b"filesTotal",
        BytesDoneRole: b"bytesDone",
        BytesTotalRole: b"bytesTotal",
        SpeedRole: b"speed",
        EtaRole: b"eta",
        ThumbRole: b"thumb",
        KindRole: b"kind",
        ErrorRole: b"error",
        PageUrlRole: b"pageUrl",
        SaveDirRole: b"saveDir",
        ActiveRole: b"isActive",
        DetailRole: b"detailText",
    }

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows: list[dict] = []
        self._index_by_id: dict[str, int] = {}

    def roleNames(self) -> dict:  # noqa: N802
        return self._ROLES

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):  # noqa: N802
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        name = self._ROLES.get(role)
        if not name:
            return None
        return self._rows[index.row()].get(name.decode(), None)

    # ------------------------------------------------------------------
    @Slot(object)
    def upsert(self, task: DownloadTask) -> None:
        """新增或更新一行（主线程调用）."""
        row = self._snapshot(task)
        tid = row["taskId"]
        existing = self._index_by_id.get(tid)
        if existing is not None:
            self._rows[existing] = row
            idx = self.index(existing, 0)
            self.dataChanged.emit(idx, idx, list(self._ROLES.keys()))
            return
        self.beginInsertRows(QModelIndex(), 0, 0)
        self._rows.insert(0, row)
        for key in self._index_by_id:
            self._index_by_id[key] += 1
        self._index_by_id[tid] = 0
        self.endInsertRows()

    @Slot(str)
    def remove(self, task_id: str) -> None:
        row = self._index_by_id.pop(task_id, None)
        if row is None:
            return
        self.beginRemoveRows(QModelIndex(), row, row)
        self._rows.pop(row)
        for key in self._index_by_id:
            if self._index_by_id[key] > row:
                self._index_by_id[key] -= 1
        self.endRemoveRows()

    @Slot()
    def clearFinished(self) -> None:  # noqa: N802
        keep = [r for r in self._rows
                if r.get("status") not in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value)]
        if len(keep) == len(self._rows):
            return
        self.beginResetModel()
        self._rows = keep
        self._index_by_id = {r["taskId"]: i for i, r in enumerate(keep)}
        self.endResetModel()

    # ------------------------------------------------------------------
    @staticmethod
    def _snapshot(task: DownloadTask) -> dict:
        work = task.work
        site = _site_key(work.site)
        status = _status_key(task.status)
        progress = task.progress
        detail = (f"{task.files_done}/{task.files_total} 个文件"
                  if task.files_total else "等待解析")
        return {
            "taskId": task.task_id,
            "title": task.title,
            "author": task.author,
            "site": site,
            "siteLabel": SITE_LABELS.get(work.site, site),
            "siteColor": SITE_COLORS.get(f"#{site}", "#8E8E93"),
            "status": status,
            "statusText": task.status_text,
            "progress": round(progress, 4),
            "filesDone": task.files_done,
            "filesTotal": task.files_total,
            "bytesDone": float(task.bytes_done),
            "bytesTotal": float(task.bytes_total),
            "speed": round(task.speed, 1),
            "eta": round(task.eta, 1),
            "thumb": work.thumbnail_url or "",
            "kind": work.kind or "image",
            "error": task.error or "",
            "pageUrl": work.page_url or "",
            "saveDir": task.save_dir or "",
            "isActive": task.is_active,
            "detailText": detail,
        }


# ======================================================================
# 过滤代理（队列页：站点 + 状态筛选）
# ======================================================================
class TaskFilterModel(QSortFilterProxyModel):
    """对 TaskListModel 做站点/状态过滤（QML 直接设置）."""

    _ACTIVE_STATUSES = (TaskStatus.DOWNLOADING.value, TaskStatus.RESOLVING.value)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._site = ""
        self._status = ""

    @Slot(str)
    def setSiteFilter(self, site_key: str) -> None:  # noqa: N802
        self._site = site_key or ""
        self.invalidateFilter()

    @Slot(str)
    def setStatusFilter(self, status_key: str) -> None:  # noqa: N802
        self._status = status_key or ""
        self.invalidateFilter()

    def filterAcceptsRow(self, row: int, parent: QModelIndex) -> bool:  # noqa: N802
        model = self.sourceModel()
        idx = model.index(row, 0, parent)
        if self._site and model.data(idx, TaskListModel.SiteRole) != self._site:
            return False
        if not self._status:
            return True
        status = model.data(idx, TaskListModel.StatusRole)
        if self._status == "active":
            return status in self._ACTIVE_STATUSES
        if self._status == "pending":
            return status == TaskStatus.PENDING.value
        if self._status == "paused":
            return status == TaskStatus.PAUSED.value
        if self._status == "done":
            return status == TaskStatus.DONE.value
        if self._status == "failed":
            return status == TaskStatus.FAILED.value
        return True


# ======================================================================
# 日志模型
# ======================================================================
class LogModel(QAbstractListModel):
    """运行日志（尾部追加，超上限自动裁剪头部）."""

    TimeRole = Qt.UserRole + 1
    LevelRole = Qt.UserRole + 2
    NameRole = Qt.UserRole + 3
    MessageRole = Qt.UserRole + 4

    _ROLES = {
        TimeRole: b"time",
        LevelRole: b"level",
        NameRole: b"name",
        MessageRole: b"message",
    }
    MAX_ROWS = 3000

    logArrived = Signal(object)   # 由 logbus 工作线程发出 → 排队到主线程

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows: list[tuple[str, str, str, str]] = []
        self.logArrived.connect(self._append)
        for entry in bus.history()[-500:]:
            self._rows.append(self._entry_tuple(entry))
        bus.subscribe(lambda entry: self.logArrived.emit(entry))

    def roleNames(self) -> dict:  # noqa: N802
        return self._ROLES

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):  # noqa: N802
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        row = self._rows[index.row()]
        mapping = {self.TimeRole: 0, self.LevelRole: 1, self.NameRole: 2, self.MessageRole: 3}
        pos = mapping.get(role)
        return row[pos] if pos is not None else None

    # ------------------------------------------------------------------
    @staticmethod
    def _entry_tuple(entry: LogEntry) -> tuple[str, str, str, str]:
        return (entry.time, entry.level, entry.name, entry.message)

    @Slot(object)
    def _append(self, entry: LogEntry) -> None:
        at_end = len(self._rows) >= self.MAX_ROWS
        if at_end:
            self.beginRemoveRows(QModelIndex(), 0, 0)
            self._rows.pop(0)
            self.endRemoveRows()
        row = len(self._rows)
        self.beginInsertRows(QModelIndex(), row, row)
        self._rows.append(self._entry_tuple(entry))
        self.endInsertRows()

    @Slot()
    def clear(self) -> None:
        self.beginResetModel()
        self._rows.clear()
        self.endResetModel()


# ======================================================================
# 应用桥
# ======================================================================
class AppBridge(QObject):
    """QML 命令入口 + UI 信号源."""

    taskUpdated = Signal(object)          # → TaskListModel.upsert
    previewReady = Signal(object)         # list[dict] 解析结果
    previewStarted = Signal(str)          # 解析中的 URL
    previewFailed = Signal(str)
    settingsChanged = Signal()
    cookiesChanged = Signal(str)
    toastRequested = Signal(str)
    statsTick = Signal()                  # 任务状态变化 → QML 刷新统计

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.scheduler = Scheduler(on_update=self._on_task_update)
        self._parse_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="aurora-parse")
        self._preview: list[WorkItem] = []
        self._yt_options: dict = {}   # 添加页「YouTube 专用面板」当前选项

    # ------------------------------------------------------------------
    # Scheduler → UI
    # ------------------------------------------------------------------
    def _on_task_update(self, task: DownloadTask) -> None:
        # 可能来自工作线程：emit 后由 Qt 排队到主线程送达模型
        self.taskUpdated.emit(task)
        self.statsTick.emit()

    # ------------------------------------------------------------------
    # 解析预览
    # ------------------------------------------------------------------
    @Slot(str)
    def parseUrl(self, url: str) -> None:  # noqa: N802
        url = (url or "").strip()
        if not url:
            self.previewFailed.emit("请输入作品或作者主页链接")
            return
        self.previewStarted.emit(url)
        self._parse_pool.submit(self._do_parse, url)

    def _do_parse(self, url: str) -> None:
        from .extractors import registry
        try:
            works = registry.resolve(url)
            if not works:
                raise ValueError("未解析到任何作品")
            self._preview = works
            self.previewReady.emit([self._work_dict(i, w) for i, w in enumerate(works)])
        except Exception as exc:  # noqa: BLE001 解析失败给用户可读提示
            self._preview = []
            log.warning("解析失败 %s: %s", url, exc)
            self.previewFailed.emit(str(exc))

    @Slot(str)
    def quickAdd(self, url: str) -> None:  # noqa: N802
        """跳过预览，直接解析全部并入队."""
        url = (url or "").strip()
        if not url:
            self.previewFailed.emit("请输入作品或作者主页链接")
            return
        self.previewStarted.emit(url)
        self._parse_pool.submit(self._do_quick_add, url)

    def _do_quick_add(self, url: str) -> None:
        from .extractors import registry
        try:
            works = registry.resolve(url)
            if not works:
                raise ValueError("未解析到任何作品")
        except Exception as exc:  # noqa: BLE001
            log.warning("快速添加失败 %s: %s", url, exc)
            self.previewFailed.emit(str(exc))
            return
        for work in works:
            self._apply_yt_options(work)
            self.scheduler.enqueue(DownloadTask(work=work))
        self.toastRequested.emit(f"已加入 {len(works)} 个下载任务")
        self.previewFailed.emit("")   # 空串 = 关闭添加页加载态

    @Slot("QVariantList", result=int)
    def enqueueSelected(self, indices) -> int:  # noqa: N802
        """把预览中勾选的作品入队，返回入队数量."""
        count = 0
        for raw in indices or []:
            try:
                idx = int(raw)
            except (TypeError, ValueError):
                continue
            if 0 <= idx < len(self._preview):
                work = self._preview[idx]
                self._apply_yt_options(work)
                self.scheduler.enqueue(DownloadTask(work=work))
                count += 1
        if count:
            self.toastRequested.emit(f"已加入 {count} 个下载任务")
        self._preview = []
        return count

    @Slot(result=int)
    def previewCount(self) -> int:  # noqa: N802
        return len(self._preview)

    @Slot()
    def clearPreview(self) -> None:  # noqa: N802
        self._preview = []

    # ------------------------------------------------------------------
    # YouTube 专用面板选项（添加页 → 入队任务）
    # ------------------------------------------------------------------
    @Slot("QVariantMap")
    def setYoutubeOptions(self, options) -> None:  # noqa: N802
        """暂存添加页 YouTube 面板选项，入队时写入每个 YouTube 任务."""
        self._yt_options = dict(options or {})

    def _apply_yt_options(self, work: WorkItem) -> None:
        """把当前面板选项快照到 YouTube 任务（任务级优先于全局默认）."""
        if work.site == Site.YOUTUBE and self._yt_options:
            work.extra["yt_opts"] = dict(self._yt_options)

    def _work_dict(self, index: int, work: WorkItem) -> dict:
        site = _site_key(work.site)
        return {
            "index": index,
            "site": site,
            "siteLabel": SITE_LABELS.get(work.site, site),
            "siteColor": SITE_COLORS.get(f"#{site}", "#8E8E93"),
            "title": work.display_title,
            "author": work.author or "未知作者",
            "workId": work.work_id,
            "kind": work.kind,
            "thumb": work.thumbnail_url or "",
            "pageUrl": work.page_url or "",
        }

    # ------------------------------------------------------------------
    # 任务操作
    # ------------------------------------------------------------------
    @Slot(str)
    def pauseTask(self, task_id: str) -> None:  # noqa: N802
        self.scheduler.pause(task_id)

    @Slot(str)
    def resumeTask(self, task_id: str) -> None:  # noqa: N802
        self.scheduler.resume(task_id)

    @Slot(str)
    def retryTask(self, task_id: str) -> None:  # noqa: N802
        self.scheduler.retry(task_id)

    @Slot(str)
    def cancelTask(self, task_id: str) -> None:  # noqa: N802
        self.scheduler.cancel(task_id)

    @Slot(str)
    def removeTask(self, task_id: str) -> None:  # noqa: N802
        self.scheduler.remove(task_id)

    @Slot()
    def retryAllFailed(self) -> None:  # noqa: N802
        for task in self.scheduler.all_tasks():
            if _status_key(task.status) == TaskStatus.FAILED.value:
                self.scheduler.retry(task.task_id)

    @Slot()
    def clearFinishedTasks(self) -> None:  # noqa: N802
        for task in self.scheduler.all_tasks():
            if _status_key(task.status) in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value):
                self.scheduler.remove(task.task_id)

    @Slot(str)
    def openFolder(self, task_id: str) -> None:  # noqa: N802
        from PySide6.QtGui import QDesktopServices
        task = self.scheduler.get(task_id)
        path = (task.save_dir if task and task.save_dir else ConfigStore.get().download_dir)
        try:
            Path(path).mkdir(parents=True, exist_ok=True)
        except OSError:
            path = ConfigStore.get().download_dir
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot(str)
    def openUrl(self, url: str) -> None:  # noqa: N802
        from PySide6.QtGui import QDesktopServices
        if url:
            QDesktopServices.openUrl(QUrl(url))

    @Slot(str, result="QVariantList")
    def taskFiles(self, task_id: str):  # noqa: N802
        task = self.scheduler.get(task_id)
        if not task or not task.work.files:
            return []
        return [{
            "filename": f.filename,
            "size": float(f.size),
            "done": bool(f.done),
            "url": f.url,
            "isZip": f.is_zip,
        } for f in task.work.files]

    @Slot(str, result="QVariantMap")
    def taskDetail(self, task_id: str):  # noqa: N802
        task = self.scheduler.get(task_id)
        if not task:
            return {}
        work = task.work
        return {
            "taskId": task.task_id,
            "title": task.title,
            "author": task.author,
            "site": _site_key(work.site),
            "siteLabel": SITE_LABELS.get(work.site, _site_key(work.site)),
            "siteColor": SITE_COLORS.get(f"#{_site_key(work.site)}", "#8E8E93"),
            "status": _status_key(task.status),
            "statusText": task.status_text,
            "progress": task.progress,
            "speed": float(task.speed),
            "eta": float(task.eta),
            "bytesDone": float(task.bytes_done),
            "bytesTotal": float(task.bytes_total),
            "filesDone": task.files_done,
            "filesTotal": task.files_total,
            "error": task.error or "",
            "pageUrl": work.page_url or "",
            "saveDir": task.save_dir or "",
            "thumb": work.thumbnail_url or "",
            "kind": work.kind or "image",
        }

    # ------------------------------------------------------------------
    # 统计与格式化
    # ------------------------------------------------------------------
    @Slot(result="QVariantMap")
    def stats(self):  # noqa: N802
        tasks = self.scheduler.all_tasks()
        counts = {"active": 0, "pending": 0, "paused": 0, "done": 0, "failed": 0, "cancelled": 0}
        speed = 0.0
        for task in tasks:
            status = _status_key(task.status)
            if status in (TaskStatus.DOWNLOADING.value, TaskStatus.RESOLVING.value):
                counts["active"] += 1
            elif status in counts:
                counts[status] += 1
            if status == TaskStatus.DOWNLOADING.value:
                speed += task.speed
        return {
            "total": len(tasks),
            "active": counts["active"],
            "pending": counts["pending"],
            "paused": counts["paused"],
            "done": counts["done"],
            "failed": counts["failed"],
            "cancelled": counts["cancelled"],
            "speed": speed,
        }

    @staticmethod
    def formatBytes(n: float) -> str:  # noqa: N802
        n = float(n or 0)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if n < 1024 or unit == "TB":
                return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
            n /= 1024
        return f"{n:.1f} TB"

    @Slot(float, result=str)
    def formatSize(self, n: float) -> str:  # noqa: N802
        return self.formatBytes(n)

    @Slot(float, result=str)
    def formatSpeed(self, n: float) -> str:  # noqa: N802
        if n <= 0:
            return "—"
        return f"{self.formatBytes(n)}/s"

    @Slot(float, result=str)
    def formatEta(self, seconds: float) -> str:  # noqa: N802
        seconds = float(seconds or 0)
        if seconds <= 0:
            return "—"
        seconds = int(seconds)
        if seconds >= 3600:
            return f"{seconds // 3600}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"
        return f"{seconds // 60}:{seconds % 60:02d}"

    # ------------------------------------------------------------------
    # 设置
    # ------------------------------------------------------------------
    @Slot(result="QVariantMap")
    def getSettings(self):  # noqa: N802
        cfg = ConfigStore.get()
        data = {name: getattr(cfg, name) for name in AppConfig.__dataclass_fields__}
        data["cookies"] = {site: cookie_store.count(site) for site in cookie_store.SITE_DOMAINS}
        data["thumbsDir"] = str(cache_dir())
        return data

    @Slot("QVariantMap", result=bool)
    def saveSettings(self, data) -> bool:  # noqa: N802
        changes = dict(data or {})
        changes.pop("cookies", None)
        changes.pop("thumbsDir", None)
        # 数值范围保护
        if "max_concurrency" in changes:
            changes["max_concurrency"] = max(1, min(8, int(changes["max_concurrency"] or 3)))
        if "retries" in changes:
            changes["retries"] = max(0, min(10, int(changes["retries"] or 0)))
        if "batch_limit" in changes:
            changes["batch_limit"] = max(1, min(5000, int(changes["batch_limit"] or 500)))
        if "retry_backoff" in changes:
            base = float(changes["retry_backoff"] or 1.5)
            changes["retry_backoff"] = max(0.5, min(30.0, base))
        if "fa_request_interval" in changes:
            base = float(changes["fa_request_interval"] or 1.0)
            changes["fa_request_interval"] = max(0.0, min(10.0, base))
        if "youtube_height" in changes:
            changes["youtube_height"] = int(changes["youtube_height"] or 0)
        if "youtube_audio_abr" in changes:
            changes["youtube_audio_abr"] = int(changes["youtube_audio_abr"] or 0)
        if changes.get("youtube_mode") not in ("video", "audio"):
            changes["youtube_mode"] = "video"
        if changes.get("youtube_container") not in ("auto", "mp4", "mkv"):
            changes["youtube_container"] = "auto"
        if changes.get("youtube_audio_fmt") not in ("native", "mp3", "m4a"):
            changes["youtube_audio_fmt"] = "native"
        ConfigStore.update(changes)
        self.settingsChanged.emit()
        self.toastRequested.emit("设置已保存")
        return True

    @Slot(str, result=str)
    def chooseFolder(self, current: str) -> str:  # noqa: N802
        from PySide6.QtWidgets import QFileDialog
        start = current or str(Path.home())
        path = QFileDialog.getExistingDirectory(None, "选择下载目录", start)
        return path or ""

    # ------------------------------------------------------------------
    # Cookie 管理
    # ------------------------------------------------------------------
    @Slot(str, result=str)
    def cookiesRaw(self, site: str) -> str:  # noqa: N802
        return cookie_store.load_raw(site)

    @Slot(str, str, result=int)
    def cookiesSaveSimple(self, site: str, text: str) -> int:  # noqa: N802
        count = cookie_store.save_simple_pairs(site, text)
        if count:
            self.cookiesChanged.emit(site)
            self.toastRequested.emit(f"已保存 {count} 条 Cookie")
        return count

    @Slot(str, result=str)
    def cookiesImport(self, site: str) -> str:  # noqa: N802
        from PySide6.QtWidgets import QFileDialog
        filename, _ = QFileDialog.getOpenFileName(
            None, "导入 cookies.txt", str(Path.home()),
            "Cookie 文件 (*.txt);;所有文件 (*)")
        if not filename:
            return ""
        count = cookie_store.import_netscape_file(site, filename)
        if count:
            self.cookiesChanged.emit(site)
            msg = f"已导入 {count} 条 Cookie"
        else:
            msg = "未识别到有效 Cookie，请检查文件格式"
        self.toastRequested.emit(msg)
        return msg

    @Slot(str)
    def cookiesClear(self, site: str) -> None:  # noqa: N802
        path = cookie_store.cookie_file(site)
        try:
            if path.is_file():
                path.unlink()
        except OSError as exc:
            log.warning("删除 Cookie 失败: %s", exc)
        self.cookiesChanged.emit(site)
        self.toastRequested.emit("已清除该站点 Cookie")

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------
    @Slot()
    def shutdown(self) -> None:
        try:
            self.scheduler.shutdown()
        except Exception:  # noqa: BLE001
            pass
