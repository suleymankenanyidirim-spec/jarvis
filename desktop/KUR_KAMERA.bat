@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo JARVIS v2.8 kamera paketleri kuruluyor (opencv, mediapipe, pyautogui)...
py -m pip install opencv-python mediapipe pyautogui pyperclip
if not exist vision\models mkdir vision\models
set BASE=https://storage.googleapis.com/mediapipe-models
if not exist vision\models\hand_landmarker.task (
  echo El modeli indiriliyor...
  powershell -NoProfile -Command "Invoke-WebRequest '%BASE%/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task' -OutFile 'vision\models\hand_landmarker.task' -UseBasicParsing"
)
if not exist vision\models\face_landmarker.task (
  echo Yuz modeli indiriliyor...
  powershell -NoProfile -Command "Invoke-WebRequest '%BASE%/face_landmarker/face_landmarker/float16/latest/face_landmarker.task' -OutFile 'vision\models\face_landmarker.task' -UseBasicParsing"
)
echo Tamam. JARVIS'i ac, M tusuyla KAMERA moduna gec.
pause
