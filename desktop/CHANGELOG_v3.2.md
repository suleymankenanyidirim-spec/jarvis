# JARVIS v3.2 — İKİ HAT BİRLEŞTİ

v2.7'den sonra JARVIS iki ayrı yolda gelişmişti:
- **C:\JARVIS** (v2.8 bilgi deposu → v2.9 yazı kutusu → v3.0 görsel kartlar → v3.1 Piper)
- **notlar\JARVIS_v2.8_kamera** (kamera/jestler, bulut beyin, öğrenme döngüsü, bilgisayar kontrolü) → v2.9_araclar

v3.2 ikisinin hepsini içerir. Taban C:\JARVIS (her gün kullanılan); `data/` ve `config_local.py` oradan geldi.
C:\JARVIS ve eski klasörlere dokunulmadı. İki hattın değişiklik notları: `CHANGELOG_v2.8.md` … `CHANGELOG_v3.1.md`
(C:\JARVIS hattı), `CHANGELOG_v2.8_kamera.md`, `CHANGELOG_v2.9_araclar.md` (kamera hattı).

## Kamera hattından gelenler
- Kamera modu, jestler, yüz ifadesi, geniş kamera (vücut + 3B küp), elle masaüstü kontrolü (`vision/`, `interface/camera_hud.py`).
  "Geniş kamerayı aç" artık çalışıyor. Kurulum: `KUR_KAMERA.bat` (opencv + mediapipe; requirements.txt'e eklendi).
- Zırh hologramı (H), masaüstü logosu, üst şerit (saat/hava), sistem paneli (S), hava paneli (W).
- Bulut beyin: Claude / GPT / Gemini (`core/providers.py`, HUD → AYARLAR → YAPAY ZEKA). Claude anahtarı taşındı.
  Telefon akışı (ask_stream) da bulut beyinle çalışır; bulut hata verirse yerel Ollama'ya düşer.
- Ekrana bakma ve bilgisayarı kullanma araçları (`core/computer.py`).
- Sürekli öğrenme döngüsü + `ogren_arka_plan.py`; notlar artık C:\JARVIS hattının bilgi deposuna (KNOWLEDGE_DIR) yazılır.
  Öğrenme durumu (`ogrenme_durumu.json`, günlük) taşındı.
- v2.9 araçları: kurulu her uygulamayı aç/kapat, hatırlatıcı/zamanlayıcı, ses/medya, beyin değiştirme.

## Birleştirmede verilen kararlar
- **Hava:** C:\JARVIS'in hava kartı kullanılır (her şehir). Sesli/yazılı hava soruları karta gider; eski panel yalnızca W
  tuşuyla (ya da `VISUAL_CARDS = False` iken) açılır. Kamera hattının ayrı `get_weather` aracı kaldırıldı.
- **Araç seçimi:** C:\JARVIS'in konu grupları + kamera hattının konu kelimeleri birlikte (toplam 41 araç).
- **Telefon:** bilgisayarı/ekranı/kamerayı kullanan yeni araçlar telefondan varsayılan kapalı (computer_task, klavye,
  fare, ekran görüntüsü, kamera, beyin değiştirme). Hatırlatıcı, medya, pencere listesi telefona açık.
- **HUD ayarları** (ses V3, çekirdek görünüm) C:\JARVIS'ten.
- **Sürüm** 3.2.0: GitHub'daki eski sürüm otomatik güncellemeyle bunun üstüne yazılmaz.

## Düzeltilen hatalar
- Araç konu kelimelerinde Türkçe ı/i karışması: "nasılsın" içindeki "sıl" "sil" (hafıza silme) sayılıyordu.
- Bulut beyinde çok turlu araç çağrılarında cevaplar yanlış çağrıyla eşleşebiliyordu (tool_call_id).

## Testler
366 test; yalnızca C:\JARVIS'te de önceden başarısız olan 2 `test_paths` testi hata veriyor.
Kamera hattının 98 bozuk testi artık yok. Gerçek açılış denendi (HUD, ses tanıma, telefon sunucusu, kamera).
