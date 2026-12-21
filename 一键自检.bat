@echo off
chcp 65001 >nul
cd /d "%~dp0"

title 九阴日常助手 - 自检
set "DIR=%~dp0dist\JiuYinDance"
if not exist "%DIR%\JiuYinDance.exe" set "DIR=I:\Program Files (x86)\JiuYinDance"
if not exist "%DIR%\JiuYinDance.exe" (
    echo [x] 没找到 JiuYinDance.exe
    pause
    exit /b 1
)

echo [i] 正在自检: %DIR%\JiuYinDance.exe
pushd "%DIR%"
"JiuYinDance.exe" --selfcheck
popd

set "REPORT=%LOCALAPPDATA%\JiuYinDance\logs\selfcheck.txt"
if exist "%REPORT%" (
    echo.
    type "%REPORT%"
)
pause
