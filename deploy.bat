@echo off
rem Copy the sensor node code to the Raspberry Pi Pico 2 W via mpremote.
setlocal
cd /d "%~dp0"

where mpremote >nul 2>&1
if errorlevel 1 (
    echo mpremote not found. Install it with: pip install mpremote
    exit /b 1
)

if not exist "src\config.py" (
    echo src\config.py not found.
    echo Copy src\config.py.example to src\config.py and edit it first.
    exit /b 1
)

echo Copying files to the device...
mpremote cp src/bme680.py src/wifi.py src/main.py src/config.py :
if errorlevel 1 (
    echo Copy failed. Is the Pico connected via USB?
    exit /b 1
)

echo Resetting the device...
mpremote reset

echo Done. Watch the logs with: mpremote repl
endlocal
