"""Aurora Downloader 入口.

装配 Qt 模型 / 桥接层 / 缩略图缓存，加载 QML 主界面。

用法:
    python main.py            正常启动
    python main.py --smoke    冒烟验证：依次加载全部页面后自动退出
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# 冻结打包（PyInstaller）时数据文件解包在 _MEIPASS（onedir 模式即 _internal 目录）
if getattr(sys, "frozen", False):
    ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    ROOT = Path(__file__).resolve().parent

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtQuickControls2 import QQuickStyle

# 必须在创建 QGuiApplication 之前设置；Basic 样式保证自绘 Look 在各平台一致
QQuickStyle.setStyle("Basic")

from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402  （文件对话框需要 QtWidgets）

# Windows 专属：让 Qt 插件（如 QtQuick.Controls 的 Basic 样式插件）能找到
# PySide6 目录内的依赖 DLL。仅靠 PySide6 自带的 PATH 修补在受限 DLL 搜索模式下
# 不生效（进程调用过 os.add_dll_directory 后 PATH 不再参与依赖解析），
# 必须显式把包目录加入 DLL 搜索路径。
if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
    import PySide6 as _pyside

    os.add_dll_directory(str(Path(_pyside.__file__).resolve().parent))

from aurora.logbus import get_logger, setup_logging  # noqa: E402
from aurora.qtbridge import AppBridge, LogModel, TaskFilterModel, TaskListModel  # noqa: E402
from aurora.thumbs import ThumbnailCache  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    setup_logging()
    log = get_logger("aurora.main")

    app = QApplication(argv)
    app.setApplicationName("Aurora Downloader")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("Koushigehiro")
    app.setQuitOnLastWindowClosed(True)

    icon_file = ROOT / "assets" / "aurora.ico"
    if icon_file.is_file():
        app.setWindowIcon(QIcon(str(icon_file)))

    # ---------------- 模型与桥接 ----------------
    task_model = TaskListModel()
    filter_model = TaskFilterModel()
    filter_model.setSourceModel(task_model)

    log_model = LogModel()          # 订阅 logbus（须在 setup_logging 之后创建）
    bridge = AppBridge()
    thumbs = ThumbnailCache()

    # Scheduler 工作线程 → 信号自动排队到主线程 → 模型
    bridge.taskUpdated.connect(task_model.upsert)

    # ---------------- QML 引擎 ----------------
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(ROOT / "qml"))   # `import theme` 单例

    def _on_qml_warnings(warnings) -> None:
        for warning in warnings:
            log.error("QML: %s", warning.toString())

    engine.warnings.connect(_on_qml_warnings)

    ctx = engine.rootContext()
    ctx.setContextProperty("QueueModel", filter_model)
    ctx.setContextProperty("LogModel", log_model)
    ctx.setContextProperty("Bridge", bridge)
    ctx.setContextProperty("Thumbnails", thumbs)

    engine.load(QUrl.fromLocalFile(str(ROOT / "qml" / "Main.qml")))
    if not engine.rootObjects():
        log.error("QML 加载失败，请检查上方错误输出")
        return 1

    def _shutdown() -> None:
        bridge.shutdown()
        thumbs.shutdown()

    app.aboutToQuit.connect(_shutdown)
    log.info("Aurora Downloader 已启动（数据目录: %APPDATA%/AuroraDL）")

    if "--smoke" in argv:
        # 自动化冒烟：依次切换全部页面（触发懒加载 Loader 与各页绑定），最后退出
        root = engine.rootObjects()[0]

        def _smoke_switch(page: int) -> None:
            root.setProperty("currentPage", page)
            log.info("smoke: currentPage -> %s", root.property("currentPage"))

        for step, page in enumerate((1, 2, 3, 0), start=1):
            QTimer.singleShot(1000 * step, lambda p=page: _smoke_switch(p))
        QTimer.singleShot(5200, app.quit)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
