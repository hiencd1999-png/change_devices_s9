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
echo   TOOL 1 - CAI ROM (ROM + ROM)
echo ============================================
echo.
echo  Dat file ZIP cua ROM vao thu muc data\rom\
echo  May can: da co TWRP + da bat USB debugging (hoac dang o TWRP)
echo.
set "ROMPATH="
set /p ROMPATH=Duong dan ROM (Enter = lay trong data\rom\): 
set "FMT="
set /p FMT=Format data truoc khi cai? (y/N): 
set "ARGS=--yes"
if not "%ROMPATH%"=="" set ARGS=%ARGS% --rom "%ROMPATH%"
if /i "%FMT%"=="y" set ARGS=%ARGS% --format
echo.
%PY% -X utf8 -m otispc.cli flash %ARGS%
echo.
pause
