@echo off
echo ========================================
echo   ISOFlasher - Build Script
echo ========================================
echo.

echo [1/3] Installing dependencies...
pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo ERROR: Failed to install dependencies
    pause
    exit /b 1
)

echo [2/3] Installing PyInstaller...
pip install pyinstaller --quiet
if errorlevel 1 (
    echo ERROR: Failed to install PyInstaller
    pause
    exit /b 1
)

echo [3/3] Building ISOFlasher.exe...
pyinstaller ISOFlasher.spec --clean --noconfirm
if errorlevel 1 (
    echo ERROR: Build failed - see output above
    pause
    exit /b 1
)

echo.
echo ========================================
echo   BUILD COMPLETE!
echo   Your exe is in: dist\ISOFlasher.exe
echo ========================================
echo.
pause
