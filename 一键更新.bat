@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

title 九阴日常助手 - 一键更新
set "SRC=%~dp0dist\JiuYinDance"
set "DST=I:\Program Files (x86)\JiuYinDance"

net session >nul 2>&1
if errorlevel 1 (
    echo [i] 需要管理员权限，正在以管理员身份重新启动...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

if not exist "%SRC%\JiuYinDance.exe" (
    echo [x] 没找到打包产物: %SRC%
    echo     请先运行 一键打包.bat
    pause
    exit /b 1
)

tasklist /FI "IMAGENAME eq JiuYinDance.exe" 2>nul | "%SystemRoot%\System32\find.exe" /I "JiuYinDance.exe" >nul
if not errorlevel 1 (
    echo [!] 请先关闭正在运行的“九阴日常助手”，再执行本脚本。
    pause
    exit /b 1
)

if exist "%DST%\JiuYinDance.exe" (
    set "N=1"
    :findbak
    if exist "%DST%_backup_!N!" (
        set /a N+=1
        goto findbak
    )
    echo [i] 备份旧版本到: "%DST%_backup_!N!"
    xcopy "%DST%" "%DST%_backup_!N!" /E /I /Q /Y >nul
    echo [i] 清理旧程序文件（保留 app_config.ini 和截图目录）
    rd /s /q "%DST%\_internal" 2>nul
    del /q "%DST%\JiuYinDance.exe" 2>nul
)

echo [i] 复制新版本...
robocopy "%SRC%" "%DST%" /E /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
    echo [x] 复制失败。请确认已用管理员身份运行，且程序已关闭。
    pause
    exit /b 1
)

echo.
echo [√] 更新完成: %DST%
echo     双击 JiuYinDance.exe 即可使用。
pause
