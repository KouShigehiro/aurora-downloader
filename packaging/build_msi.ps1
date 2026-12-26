# Aurora Downloader — 一键构建 Windows MSI 安装包
# 用法:  .\packaging\build_msi.ps1
# 产物:  dist\installer\AuroraDownloader-1.0.0-x64.msi
# 依赖:  .venv（PyInstaller/Pillow）、WiX Toolset v5（wix 命令）
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "未找到 .venv，请先运行 run.bat 初始化环境" }

# ---------- 1) 应用图标 ----------
Write-Host "[1/3] 生成应用图标 ..."
& $Py packaging\make_icon.py

# ---------- 2) PyInstaller onedir ----------
Write-Host "[2/3] PyInstaller 构建 onedir（首次较慢）..."
& $Py -m PyInstaller --noconfirm --clean packaging\aurora.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }

$AppDir = Join-Path $Root "dist\Aurora Downloader"
if (-not (Test-Path (Join-Path $AppDir "Aurora Downloader.exe"))) {
    throw "构建产物缺失: $AppDir\Aurora Downloader.exe"
}

# ---------- 3) 构建 MSI ----------
Write-Host "[3/3] 构建 MSI ..."
$OutDir = Join-Path $Root "dist\installer"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

wix build -arch x64 -d "AppSource=$AppDir" -d "IconSource=$Root\assets\aurora.ico" `
    -o "$OutDir\AuroraDownloader-1.0.0-x64.msi" packaging\installer.wxs
if ($LASTEXITCODE -ne 0) { throw "MSI 构建失败" }

Write-Host ""
Write-Host "完成: $OutDir\AuroraDownloader-1.0.0-x64.msi"
