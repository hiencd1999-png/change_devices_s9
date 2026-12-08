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
echo   TOOL 2 - DOI MAY (profile)
echo ============================================
echo.
echo  Model dung duoc tren S9 Exynos 9810:
echo    s9_g960f      SM-G960F      (1 SIM, quoc te)
echo    s9_g960f_ds   SM-G960F/DS   (2 SIM, quoc te)
echo    s9_g960n      SM-G960N      (Han Quoc)
echo.
echo  Model khac SoC se bi tu choi (native + attestation doc phan cung that).
echo.
set "MODEL="
set /p MODEL=Model (Enter = ngau nhien trong 3 model tren): 
set "COUNTRY="
set /p COUNTRY=Quoc gia [vn]: 
if "%COUNTRY%"=="" set "COUNTRY=vn"
set "CARRIER="
set /p CARRIER=Nha mang (Enter = ngau nhien): 
set "SEED="
set /p SEED=Seed (Enter = ngau nhien): 
set "RSSAID="
set /p RSSAID=Reset SSAID / Android ID? [Y/n]: 
set "RGOOG="
set /p RGOOG=Reset Google GAID + GSF ID? [Y/n]: 
set "WIPE="
set /p WIPE=Xoa data app nao? (vd com.example.app, nhieu app cach nhau dau phay, Enter = khong xoa): 
set "APKDIR="
set /p APKDIR=Cai APK tu thu muc nao sau khi doi? (Enter = khong cai): 
set "ARGS="
if not "%MODEL%"=="" set ARGS=--model %MODEL%
set ARGS=%ARGS% --country %COUNTRY%
if not "%CARRIER%"=="" set ARGS=%ARGS% --carrier "%CARRIER%"
if not "%SEED%"=="" set ARGS=%ARGS% --seed %SEED%
if /i "%RSSAID%"=="n" set ARGS=%ARGS% --no-reset-ssaid
if /i "%RGOOG%"=="n" set ARGS=%ARGS% --no-reset-google
if not "%WIPE%"=="" set ARGS=%ARGS% --wipe-package %WIPE%
if not "%APKDIR%"=="" set ARGS=%ARGS% --install-dir "%APKDIR%"
echo.
%PY% -X utf8 -m otispc.cli change %ARGS%
echo.
echo  Xong thi doc report.txt trong out\profile\ de xem SSAID co doi that khong.
echo.
pause
