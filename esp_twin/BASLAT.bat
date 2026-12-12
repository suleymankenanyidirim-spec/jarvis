@echo off
REM ESP Twin'i baslatir
cd /d "%~dp0"
set "PY=python"
python --version >nul 2>nul || set "PY=py -3"
%PY% run.py %*
if errorlevel 1 pause
