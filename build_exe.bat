@echo off
chcp 65001 > nul
echo ==========================================
echo  JUSIC PRO Windows 실행 파일(.exe) 빌드
echo ==========================================
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean jusic.spec
if %ERRORLEVEL% NEQ 0 (
    echo [오류] 빌드 중 문제가 발생했습니다.
    pause
    exit /b 1
)
copy /Y "dist\JusicPro.exe" "JusicPro.exe" > nul
echo.
echo [완료] 실행 파일이 생성되었습니다:
echo  - %~dp0dist\JusicPro.exe
echo  - %~dp0JusicPro.exe
pause
