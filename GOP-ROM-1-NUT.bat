@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist "OTIS-PC.exe" (
  echo.
  echo Khong thay OTIS-PC.exe trong thu muc nay.
  echo Giai nen ca goi ra mot thu muc roi chay lai.
  echo.
  pause
  exit /b 1
)

echo ============================================
echo   GOP ROM + KERNEL (1 nut, 1 zip)
echo ============================================
echo.
echo Keo tha file ROM .zip vao cua so nay roi Enter.
echo (ROM goc, KHONG phai ban da gop lan truoc)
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
echo Dang gop... (ROM ~1.5 GB, mat khoang 10-30 giay)
echo.
"%~dp0OTIS-PC.exe" --cli rom-merge --rom "%ROM%" --days %D% --mode kernel --overwrite
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
  echo GOP KHONG THANH CONG - xem thong bao phia tren.
) else (
  echo Xong. File ROM moi nam CANH file ROM goc, ten co duoi -FULL.zip
  echo kem file .sha256 de doi chieu truoc khi flash.
)
echo.
pause
