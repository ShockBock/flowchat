@echo off
setlocal
if not defined MSYS2_ROOT set "MSYS2_ROOT=C:\msys64"
set "BIN=%MSYS2_ROOT%\ucrt64\bin"
set "PATH=%BIN%;%PATH%"
set "PYTHONPATH=%~dp0."
set "PYTHONUTF8=1"

"%BIN%\python.exe" -c "import cairo, gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk" 2>nul
if errorlevel 1 goto missing

start "" "%BIN%\pythonw.exe" -m flowchat %*
exit /b 0

:missing
echo Flowchat needs Python and GTK 3 from MSYS2.
echo.
echo 1. Install MSYS2 from https://www.msys2.org
echo 2. Open "MSYS2 UCRT64" from the Start menu and run:
echo.
echo pacman -S mingw-w64-ucrt-x86_64-python mingw-w64-ucrt-x86_64-python-gobject mingw-w64-ucrt-x86_64-python-cairo mingw-w64-ucrt-x86_64-gtk3
echo.
pause
exit /b 1
