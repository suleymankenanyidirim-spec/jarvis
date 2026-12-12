@echo off
REM ESP Twin bagimliliklarini kurar (bir kerelik)
cd /d "%~dp0"
set "PY=python"
python --version >nul 2>nul || set "PY=py -3"
%PY% -m pip install -r requirements.txt
if errorlevel 1 echo Kurulum basarisiz oldu. Python 3.10+ kurulu mu?
pause
