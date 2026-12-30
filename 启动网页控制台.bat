@echo off
cd /d "%~dp0"
title 汽水音乐自动化 - 网页控制台
set "PYTHONIOENCODING=utf-8"
if exist "%~dp0platform-tools\adb.exe" set "PATH=%~dp0platform-tools;%PATH%"

if not exist "%~dp0.venv\Scripts\python.exe" (
    echo [错误] 未找到虚拟环境 .venv ，请先在本目录执行：
    echo     python -m venv .venv
    echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo [启动] 正在打开网页控制台，浏览器将自动打开 http://127.0.0.1:8788/
".venv\Scripts\python.exe" qishui_gui.py

echo.
echo [退出] 控制台已退出，退出代码 %ERRORLEVEL% 。
pause
