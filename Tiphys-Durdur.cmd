@echo off
chcp 65001 >nul
title Tiphys durdur
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\pilot\pilot.ps1" durdur
echo.
pause
