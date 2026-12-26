# -*- mode: python ; coding: utf-8 -*-
r"""PyInstaller 打包配置：Aurora Downloader（onedir / windowed / x64）.

构建:
    .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean packaging\aurora.spec
产物:
    dist\Aurora Downloader\Aurora Downloader.exe
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821  （SPECPATH 由 PyInstaller 注入）

hiddenimports = (
    collect_submodules("gallery_dl")   # extractor 为动态加载，须全量收集
    + collect_submodules("yt_dlp")     # 播放列表/后处理等懒加载子模块
    + collect_submodules("yt_dlp_ejs")  # YouTube n 挑战求解脚本包（模块）
    + ["socksio"]                      # httpx SOCKS 代理支持（动态导入）
)

# 运行时数据：EJS 求解脚本（.js）+ 内置 ffmpeg 二进制（imageio-ffmpeg）
# yt_dlp 官方 PyInstaller 钩子也会收集 yt_dlp_ejs 的 .js，此处再显式声明以防钩子变更
_runtime_datas = (
    collect_data_files("yt_dlp_ejs")
    + collect_data_files("imageio_ffmpeg")
)

# 排除未引用的 Qt 模块（ PySide6 全量收集时 Qt6WebEngineCore.dll 单文件 194MB；
# 应用仅使用 QtQuick/Controls/Shapes/Effects + Core/Gui/Widgets/Qml）
_EXCLUDE_PATTERNS = (
    "Qt6WebEngine", "QtWebEngine", "qtwebengine",
    "Qt63D", "Qt3D",
    "Qt6Charts", "QtCharts",
    "Qt6DataVisualization", "QtDataVisualization",
    "Qt6Graphs", "QtGraphs",
    "Qt6Location", "QtLocation", "Qt6Positioning", "QtPositioning",
    "Qt6Multimedia", "QtMultimedia", "Qt6SpatialAudio",
    "Qt6Pdf", "QtPdf", "QtQuick/Pdf",
    "Qt6Quick3D", "QtQuick3D", "Qt6ShaderTools", "QtShaderTools",
    "Qt6Sensors", "QtSensors",
    "Qt6SerialPort", "QtSerialPort", "Qt6SerialBus", "QtSerialBus",
    "Qt6Bluetooth", "QtBluetooth", "Qt6Nfc", "QtNfc",
    "Qt6RemoteObjects", "QtRemoteObjects",
    "Qt6Scxml", "QtScxml",
    "Qt6TextToSpeech", "QtTextToSpeech",
    "Qt6WebSockets", "QtWebSockets", "Qt6WebChannel", "QtWebChannel",
    "Qt6Sql", "QtSql",
    "Qt6Test", "QtTest",
    "Qt6Help", "QtHelp", "Qt6Designer", "QtDesigner", "Qt6UiTools", "QtUiTools",
    "Qt6HttpServer", "QtHttpServer", "Qt6NetworkAuth", "QtNetworkAuth",
    "Qt6VirtualKeyboard", "QtVirtualKeyboard",
    "Qt6QuickWidgets", "QtQuickWidgets",
    "Qt6QuickTest", "QtQuickTest",
)


def _norm(path: str) -> str:
    return path.replace("\\", "/")

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "qml"), "qml"),        # 自定义 QML 界面（含 theme 单例）
        (str(ROOT / "assets"), "assets"),  # 应用图标（窗口图标/快捷方式）
    ] + _runtime_datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
    optimize=0,
)

# 剔除未引用的 Qt 模块文件
a.binaries = [b for b in a.binaries if not any(p in _norm(b[0]) for p in _EXCLUDE_PATTERNS)]
a.datas = [d for d in a.datas if not any(p in _norm(d[0]) for p in _EXCLUDE_PATTERNS)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Aurora Downloader",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,                      # GUI 程序：不显示控制台
    disable_windowed_traceback=False,   # 未捕获异常时弹窗显示回溯，便于反馈
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "aurora.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Aurora Downloader",
)
