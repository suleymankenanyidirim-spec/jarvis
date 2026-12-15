@echo off
chcp 65001 >nul
REM JARVIS v3.2 web uygulamasini (GitHub Pages) bilgisayarda uygulama penceresinde acar.
REM Pencere acilinca adres cubugundaki "Uygulamayi yukle" simgesiyle kalici olarak kurabilirsiniz.
set "URL=https://suleymankenanyidirim-spec.github.io/jarvis/"
where msedge >nul 2>nul && (start "" msedge --app="%URL%" & goto :eof)
if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" (start "" "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" --app="%URL%" & goto :eof)
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" --app="%URL%" & goto :eof)
start "" "%URL%"
