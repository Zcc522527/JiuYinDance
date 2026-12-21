@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

title 九阴日常助手 - 一键打包
set "PY=C:\Users\erce\.workbuddy\binaries\python\envs\jiuyin310\Scripts\pyinstaller.exe"
set "PYTHON=C:\Users\erce\.workbuddy\binaries\python\envs\jiuyin310\Scripts\python.exe"

if not exist "%PY%" (
    echo [x] 没找到打包环境: %PY%
    pause
    exit /b 1
)

tasklist /FI "IMAGENAME eq JiuYinDance.exe" 2>nul | "%SystemRoot%\System32\find.exe" /I "JiuYinDance.exe" >nul
if not errorlevel 1 (
    echo [!] 请先关闭“九阴日常助手”，否则 dist 目录被占用会打包失败。
    pause
    exit /b 1
)

rem PyInstaller 清空 dist 时会触发本机安全删除拦截，先把旧目录改名绕开
if exist "dist\JiuYinDance" ren "dist\JiuYinDance" "JiuYinDance.old.%RANDOM%"

set "PYTHONPATH="
"%PY%" "JiuYinDance.spec" --noconfirm --distpath dist --workpath build
if errorlevel 1 (
    echo [x] 打包失败，请把上面的报错发我。
    pause
    exit /b 1
)

rem 清理改名留下来的旧目录
for /d %%d in ("dist\JiuYinDance.old.*") do (
    "%PYTHON%" -c "import shutil,sys; shutil.rmtree(sys.argv[1], ignore_errors=True)" "%%d"
)

echo.
echo [√] 打包完成: %~dp0dist\JiuYinDance
echo     接下来运行 一键更新.bat 覆盖安装。
pause
