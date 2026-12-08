@echo off
setlocal
cd /d "%~dp0"
set "F=%~1"
if "%F%"=="" set /p F=Nhap duong dan boot.img hoac ROM.zip (hoac keo tha file vao file .bat nay): 
if "%F%"=="" goto :end
set /p D=So ngay may se bao da chay (Enter = 3): 
if "%D%"=="" set D=3
echo.
python kpatch3.py "%F%" --days %D% --zip
echo.
if errorlevel 1 (
  echo [X] KHONG VA DUOC - doc thong bao ben tren
) else (
  echo [OK] Xong. File .img va .zip nam canh file goc.
  echo      Flash bang TWRP ^(Install - chon file .zip^) hoac fastboot flash boot file.img
)
:end
pause
