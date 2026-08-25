@echo off
setlocal
cd /d "%~dp0"

set "URL=http://127.0.0.1:5057"

where py >nul 2>&1
if %errorlevel%==0 goto have_py
where python >nul 2>&1
if %errorlevel%==0 goto have_python

echo.
echo Python is not installed yet. That is a free program Boekje needs.
echo.
echo 1. Open https://www.python.org/downloads/
echo 2. Click the big yellow Download button.
echo 3. Run the installer.
echo 4. VERY IMPORTANT: tick the box "Add python.exe to PATH".
echo 5. Click Install Now, then Close.
echo 6. Double-click Start.bat again.
echo.
pause
start "" "https://www.python.org/downloads/"
exit /b 1

:have_py
if not exist ".venv" (
  echo First-time setup. This can take a minute. Leave this window open...
  py -3 -m venv .venv
  if errorlevel 1 (
    echo Could not prepare Boekje. Reinstall Python and tick "Add python.exe to PATH".
    pause
    exit /b 1
  )
)
goto install

:have_python
if not exist ".venv" (
  echo First-time setup. This can take a minute. Leave this window open...
  python -m venv .venv
  if errorlevel 1 (
    echo Could not prepare Boekje. Reinstall Python and tick "Add python.exe to PATH".
    pause
    exit /b 1
  )
)

:install
call ".venv\Scripts\activate.bat"
echo Checking the bits Boekje needs (needs internet the first time)...
python -m pip install -q --upgrade pip
if errorlevel 1 (
  echo Could not update the installer. Check your internet and try again.
  pause
  exit /b 1
)
python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo Could not download what Boekje needs. Check your internet and try again.
  pause
  exit /b 1
)

echo.
echo Boekje is starting. Your browser should open in a moment.
echo If it does not, type this in the browser address bar:
echo     %URL%
echo.
echo Keep this window open while you use Boekje.
echo When you are finished, close this window.
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul & start %URL%"
python app.py

echo.
echo Boekje has stopped. You can close this window.
pause
