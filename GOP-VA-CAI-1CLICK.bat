@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

if not exist "OTIS-PC.exe" (
  echo.
  echo Khong thay OTIS-PC.exe trong thu muc nay.
  echo Giai nen ca goi ra mot thu muc roi chay lai.
  echo.
  pause
  exit /b 1
)

echo ==================================================
echo   GOP ROM + KERNEL  -^>  1 ZIP   roi CAI LUON
echo ==================================================
echo.
echo Keo tha file ROM .zip vao cua so nay roi Enter.
echo (Phai la ROM GOC, khong phai ban da gop lan truoc)
echo.
set "ROM="
set /p ROM=Duong dan ROM: 
set "ROM=%ROM:"=%"
if not exist "%ROM%" (
  echo.
  echo Khong thay file: %ROM%
  echo.
  pause
  exit /b 1
)

set "D="
set /p D=So ngay may "da chay" (Enter = 3): 
if "%D%"=="" set "D=3"

echo.
echo [1/2] Dang gop ROM + kernel... (ROM ~1.5 GB, khoang 10-40 giay)
echo.
"%~dp0OTIS-PC.exe" --cli rom-merge --rom "%ROM%" --days %D% --mode kernel --overwrite
if errorlevel 1 (
  echo.
  echo GOP KHONG THANH CONG - xem thong bao phia tren.
  echo.
  pause
  exit /b 1
)

for %%F in ("%ROM%") do set "BASE=%%~dpnF"
set "OUT=!BASE!-FULL.zip"
echo.
if not exist "!OUT!" (
  echo Khong thay file ra: !OUT!
  echo.
  pause
  exit /b 1
)
echo File ra: !OUT!
echo.

set "FL="
set /p FL=Cai ROM luon bay gio? May phai o TWRP + cam USB (y/N): 
if /i not "%FL%"=="y" (
  echo.
  echo Da tao xong file. Tu flash trong TWRP: Install - chon !OUT!
  echo.
  pause
  exit /b 0
)

echo.
echo [2/2] Dang cai ROM gop...
echo.
"%~dp0OTIS-PC.exe" --cli flash --rom "!OUT!" --yes
if errorlevel 1 (
  echo.
  echo Cai ROM KHONG THANH CONG - xem thong bao phia tren.
) else (
  echo.
  echo XONG. May da co ROM + neo kernel trong 1 lan flash.
  echo Kiem tra sau reboot:
  echo    adb shell cat /proc/uptime
  echo    adb shell cat /proc/sys/kernel/random/boot_id
)
echo.
pause
