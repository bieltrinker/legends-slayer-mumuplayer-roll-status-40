@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    ".venv\Scripts\python.exe" -c "import cv2, numpy, tkinter" >nul 2>&1
    if not errorlevel 1 (
        start "" ".venv\Scripts\pythonw.exe" "assistente.py"
        exit /b 0
    )
)
python -c "import sys, cv2, numpy, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 (
    start "" pythonw.exe "assistente.py"
    exit /b 0
)
py -3 -c "import sys, cv2, numpy, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 (
    start "" pyw.exe -3 "assistente.py"
    exit /b 0
)
echo Para usar o assistente, instale o Python 3.12 com Tcl/Tk.
echo Depois execute Instalar.bat e abra Iniciar.bat novamente.
pause
exit /b 1
