@echo off
rem Gera a pasta dist\SwitchWave com o executavel (precisa do Python e do PyInstaller).
cd /d "%~dp0"
python -m pip install --user "pyinstaller>=6.16"
python packaging\build_exe.py
pause
