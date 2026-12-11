@echo off
setlocal EnableExtensions
title sheng boot-mode switcher (A / B / C)
cd /d "%~dp0.."

where fastboot >nul 2>&1
if errorlevel 1 (
    if exist "%~dp0..\tools\platform-tools\fastboot.exe" (
        set "PATH=%~dp0..\tools\platform-tools;%PATH%"
    ) else (
        echo [WARN] fastboot not found in PATH.
        echo        Install Android platform-tools, or put fastboot.exe in tools\platform-tools\.
        echo.
    )
)

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0switch-boot-mode.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
