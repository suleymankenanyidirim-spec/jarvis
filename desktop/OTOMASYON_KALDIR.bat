@echo off
schtasks /Delete /F /TN "JARVIS\Ogrenme_Gunluk"
schtasks /Delete /F /TN "JARVIS\Ogrenme_Oturum" 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\JARVIS Ogrenme.lnk" 2>nul
echo JARVIS ogrenme otomasyonu kaldirildi.
pause