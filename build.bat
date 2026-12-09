@echo off
REM Gera condominio.exe (requer: pip install pyinstaller)
pyinstaller --noconsole --onefile --name Condominio main.py
