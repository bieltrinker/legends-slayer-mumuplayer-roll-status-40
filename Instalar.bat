@echo off
setlocal
cd /d "%~dp0"
py -3.12 -c "import tkinter" >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv .venv
    goto instalar
)
py -3 -c "import sys, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv .venv
) else (
    python -c "import sys, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
    if errorlevel 1 goto falha
    python -m venv .venv
)
:instalar
if errorlevel 1 goto falha
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto falha
".venv\Scripts\python.exe" -c "import assistente; v = assistente.Visao(); assert v.ler(v.base).prontas == (0, 2)"
if errorlevel 1 goto falha
echo Pronto. Abra Iniciar.bat.
pause
exit /b 0
:falha
echo Nao foi possivel instalar. Verifique o Python 3.12 com Tcl/Tk e sua internet.
pause
exit /b 1
