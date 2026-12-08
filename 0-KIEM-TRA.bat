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
echo   KIEM TRA MOI TRUONG
echo ============================================
echo.
%PY% -X utf8 -m otispc.cli doctor
echo.
pause
