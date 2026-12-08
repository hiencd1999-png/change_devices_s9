@echo off
setlocal
cd /d "%~dp0"
set "F=%~1"
if "%F%"=="" set /p F=Nhap duong dan boot.img hoac ROM.zip: 
if "%F%"=="" goto :end
python kpatch3.py "%F%" --check
echo.
:end
pause
