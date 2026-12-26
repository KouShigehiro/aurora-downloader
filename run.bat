@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

rem ============================================================
rem  Aurora Downloader 一键启动脚本
rem  - 首次运行：自动创建 .venv 并安装 requirements.txt
rem  - 之后运行：直接启动 GUI
rem ============================================================

set "PY=%~dp0.venv\Scripts\python.exe"

if not exist "%PY%" (
    echo [Aurora] 未找到虚拟环境，正在创建 .venv ...
    where python >nul 2>nul
    if errorlevel 1 (
        echo [Aurora] 未找到 Python，请先安装 Python 3.10+ 并勾选 "Add to PATH"
        echo          下载地址: https://www.python.org/downloads/
        pause
        exit /b 1
    )
    python -m venv .venv
    if errorlevel 1 (
        echo [Aurora] 创建虚拟环境失败。
        pause
        exit /b 1
    )
    echo [Aurora] 正在安装依赖（首次运行需要几分钟）...
    "%PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [Aurora] 依赖安装失败，请检查网络（或配置 pip 镜像）后重试。
        pause
        exit /b 1
    )
)

echo [Aurora] 启动 Aurora Downloader ...
"%PY%" main.py %*

if errorlevel 1 (
    echo.
    echo [Aurora] 程序异常退出，请查看上方输出或日志目录 %%APPDATA%%\AuroraDL\logs
    pause
)

endlocal
