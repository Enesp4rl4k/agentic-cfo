@echo off
setlocal
chcp 65001 >nul
title Ekstreyi Anonimlestir
rem Cift tikla: dosya penceresi acilir. Ya da bir ekstre dosyasini bu dosyanin ustune surukleyip birakin.
rem Hicbir sey indirmez, kurmaz, internete cikmaz. Yalnizca bilgisayarda kurulu Python'u kullanir.
set "PY="
py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY (
  python -c "import sys" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo Bu bilgisayarda Python bulunamadi, bu yuzden arac calistirilamadi.
  echo Hicbir sey kendiliginden indirilmedi veya kurulmadi.
  echo.
  echo Ne yapabilirsiniz:
  echo   1. Python'u https://www.python.org/downloads/ adresinden kendiniz kurun
  echo      ^(kurarken "Add python.exe to PATH" kutusunu isaretleyin^), sonra bu dosyaya yeniden cift tiklayin.
  echo   2. Ya da kurmayin ve bize haber verin: ekstreyi gondermeyin, bu araci isletmenizde, sizin
  echo      bilgisayarinizda birlikte calistirin ^(dosya bilgisayarinizdan hic cikmaz^).
  echo.
  pause
  exit /b 1
)
%PY% "%~dp0baslat.py" %*
set "KOD=%ERRORLEVEL%"
exit /b %KOD%
