@echo off
rem ============================================================
rem  MIRANIKA_Browser Ч сборка единого автономного EXE
rem  –езультат: dist\MIRANIKA_Browser.exe
rem  “ребуетс€ Python 3.10+ в PATH (один раз, с python.org).
rem ============================================================
setlocal
chcp 65001 >nul
title MIRANIKA_Browser Ч сборка EXE
cd /d "%~dp0"

echo.
echo ============================================
echo   MIRANIKA_Browser Ч сборка единого EXE
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [!] Python не найден в PATH.
  echo     ”станови Python 3.10+ с https://www.python.org/downloads/
  echo     и ќЅя«ј“≈Ћ№Ќќ отметь галочку "Add Python to PATH".
  echo     «атем запусти build_browser.bat снова.
  pause
  exit /b 1
)

echo [1/4] ѕровер€ю/ставлю PyInstaller...
python -m pip install --disable-pip-version-check --upgrade pyinstaller
if errorlevel 1 (
  echo [!] Ќе удалось установить PyInstaller Ч проверь интернет и pip.
  pause
  exit /b 1
)

echo.
echo [2/4] —тавлю Pillow и собираю иконку  енни...
python -m pip install --disable-pip-version-check pillow >nul 2>nul
python browser_launcher.py --make-icon
if errorlevel 1 (
  echo [i] »конка не собралась Ч EXE соберЄтс€ со стандартной иконкой, это не ошибка.
  set "ICON_ARG="
) else (
  set "ICON_ARG=--icon assets\kenny.ico"
)

echo.
echo [3/4] «апускаю PyInstaller (--onefile --noconsole)...
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name "MIRANIKA_Browser" %ICON_ARG% --add-data "ui;ui" --add-data "assets;assets" --add-data "profile;profile" browser_launcher.py
if errorlevel 1 (
  echo.
  echo [!] ќшибка сборки Ч смотри текст выше.
  pause
  exit /b 1
)

echo.
echo [4/4] √отово.
echo.
echo   –езультат: dist\MIRANIKA_Browser.exe
echo.
echo   ѕервый запуск: двойной клик по EXE.
echo   ѕодробности Ч в README.md (пам€тка).
echo.
pause
