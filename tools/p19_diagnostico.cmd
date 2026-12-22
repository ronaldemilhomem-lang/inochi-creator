@echo off
setlocal
cd /d "%~dp0"
py -3 -V >nul 2>&1
if not errorlevel 1 (
  py -3 medir.py --somente-preflight --saida diagnostico-p19.json
) else (
  python medir.py --somente-preflight --saida diagnostico-p19.json
)
pause
