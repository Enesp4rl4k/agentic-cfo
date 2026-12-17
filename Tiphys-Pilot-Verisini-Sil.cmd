@echo off
chcp 65001 >nul
title Tiphys pilot verisini sil
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\pilot\pilot.ps1" sil
echo.
pause
