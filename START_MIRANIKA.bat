@echo off
chcp 65001 >nul
cd /d "%~dp0"
set MIRANIKA_HOME=%~dp0miranika_memory
set MIRANIKA_NETWORK_ENABLED=0
title MIRANIKA 2.1 (ANIMA-Ψ) — Командный пульт «Гранит и Янтарь»
echo [MIRANIKA 2.1] Запуск когнитивного пульта и речевого контура «Логос-7»...
python miranika_gui.py
if errorlevel 1 (
    echo [ОШИБКА] Не удалось запустить miranika_gui.py. Проверьте Python 3.12 и PyTorch.
    pause
)
