@echo off
chcp 65001 >nul
title Tiphys yerel pilot
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\pilot\pilot.ps1" baslat
echo.
pause
