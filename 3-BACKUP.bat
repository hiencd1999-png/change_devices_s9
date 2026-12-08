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
echo   BACKUP - 1 file gom cau hinh may + du lieu app
echo ============================================
echo.
set "WHAT="
set /p WHAT=Backup gi? all / profile / app / data  [all]: 
if "%WHAT%"=="" set "WHAT=all"
echo.
set "PKG="
set /p PKG=Package app (nhieu app cach nhau dau phay, Enter = TAT CA app -3): 
if "%PKG%"=="" (
  set "ARGS=--all-apps"
) else (
  set "ARGS=--package %PKG%"
)
echo.
set "APK="
set /p APK=Kem APK de cai lai sau nay? [Y/n]: 
if /i "%APK%"=="n" (set "ARGS=%ARGS% --no-apk")
echo.
%PY% -X utf8 -m otispc.cli backup --what %WHAT% %ARGS%
echo.
pause
