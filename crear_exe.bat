@echo off
rem Crea dist\gcode-conv con el programa listo para copiar a otro equipo
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv || goto error
.venv\Scripts\python -m pip install -q -r requirements.txt || goto error
.venv\Scripts\pyinstaller -y --clean --windowed --name gcode-conv --specpath build --add-data "%CD%\web;web" app.py || goto error
xcopy /e /i /q /y impresoras dist\gcode-conv\impresoras || goto error
echo.
echo Listo: copia la carpeta dist\gcode-conv entera al otro equipo.
pause
exit /b 0
:error
echo.
echo No se ha podido crear el programa.
pause
exit /b 1
