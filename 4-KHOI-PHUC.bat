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
echo   KHOI PHUC - tra lai TAT CA tu 1 file backup
echo ============================================
echo.
echo  File backup nam trong: out\backups\
echo  (keo tha file .tar.gz vao cua so nay cung duoc)
echo.
set "F="
set /p F=Duong dan file .tar.gz: 
if "%F%"=="" goto :nofile
echo.
set "MODE="
set /p MODE=Khoi phuc ca cau hinh may + du lieu app? [Y/n]: 
if /i "%MODE%"=="n" (
  set "ARGS=--apps-only"
) else (
  set "ARGS="
)
echo.
%PY% -X utf8 -m otispc.cli restore --file "%F%" --yes %ARGS%
echo.
pause
exit /b 0

:nofile
echo Chua nhap file.
pause
exit /b 1
