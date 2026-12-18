@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem JARVIS akillanma otomasyonu (yonetici izni gerekmez):
rem  1) Gorev Zamanlayicisi: her gun 03:00 (bilgisayar kapaliysa acilinca calisir)
rem  2) Baslangic klasoru: oturum acildiktan 10 dk sonra bir tur
for /f "delims=" %%P in ('py -c "import sys;print(sys.executable.replace('python.exe','pythonw.exe'))"') do set PYW=%%P
set SCRIPT=%~dp0ogren_arka_plan.py
schtasks /Create /F /TN "JARVIS\Ogrenme_Gunluk" /SC DAILY /ST 03:00 /TR "\"%PYW%\" \"%SCRIPT%\"" >nul
if %ERRORLEVEL% NEQ 0 (
  echo Gunluk gorev kurulamadi.
  pause
  exit /b 1
)
powershell -NoProfile -Command "$t=Get-ScheduledTask -TaskPath '\JARVIS\' -TaskName 'Ogrenme_Gunluk'; $t.Settings.StartWhenAvailable=$true; $t.Settings.DisallowStartIfOnBatteries=$false; $t.Settings.StopIfGoingOnBatteries=$false; Set-ScheduledTask -InputObject $t | Out-Null"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup')+'\JARVIS Ogrenme.lnk'); $s.TargetPath='%PYW%'; $s.Arguments='\"%SCRIPT%\" --bekle 600'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"
echo Kuruldu: JARVIS her gun 03:00'te ve oturum acildiktan 10 dk sonra kendi kendine ogrenecek.
echo Sonuclar: data\ogrenme_gunlugu.md   Kaldirmak icin: OTOMASYON_KALDIR.bat
pause