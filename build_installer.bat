@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating .venv...
    py -3 -m venv .venv
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm EchoDownloadManager.spec
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo PyInstaller build failed!
    pause
    exit /b %ERRORLEVEL%
)

set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo.
    echo Inno Setup 6 (ISCC.exe) not found.
    pause
    exit /b 1
)

"%ISCC%" EchoDownloadManager.iss
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Installer build failed!
    pause
    exit /b %ERRORLEVEL%
)
echo.
echo Setup installer ready: "%~dp0dist\EchoDownloadManager_Setup_1.0.0.exe"
pause
