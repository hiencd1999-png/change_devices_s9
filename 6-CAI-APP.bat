@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo.
  echo Khong thay Python. Cai Python 3.8+ tu python.org, nho tick "Add to PATH".
  echo.
  pause
  exit /b 1
)

echo ============================================
echo   CAI APK TU THU MUC TREN PC
echo ============================================
echo.
echo  Chap nhan: 1 file .apk, bo split (base + split_config),
echo             .xapk / .apks / .apkm
echo.
set "DIR="
set /p DIR=Duong dan thu muc (hoac 1 file apk): 
if "%DIR%"=="" goto :nodir
echo.
set "DRY="
set /p DRY=Xem truoc (khong cai that)? [y/N]: 
if /i "%DRY%"=="y" (
  %PY% -X utf8 -m otispc.cli install "%DIR%" --dry-run
) else (
  %PY% -X utf8 -m otispc.cli install "%DIR%"
)
echo.
pause
exit /b 0

:nodir
echo Chua nhap duong dan.
pause
exit /b 1
