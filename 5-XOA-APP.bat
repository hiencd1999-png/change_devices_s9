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
echo   XOA SACH DU LIEU APP (cookie / session)
echo ============================================
echo.
set "PKG="
set /p PKG=Package [com.example.app]: 
if "%PKG%"=="" set "PKG=com.example.app"
echo.
%PY% -X utf8 -m otispc.cli wipe-app --package %PKG% --yes
echo.
pause
