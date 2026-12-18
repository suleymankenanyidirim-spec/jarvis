# JARVIS v2.9 — ARAÇLAR

v2.8'in kopyası üzerine kuruldu (`JARVIS_v2.8_kamera` dokunulmadan duruyor). Yeni kurulum gerekmez.

## Kurulu her uygulama açılır / kapanır (core/apps.py)
- v2.8'de yalnızca 15 uygulama açılabiliyordu ("Bambu Studio izinli değil"). Artık Başlat Menüsü'ndeki
  her uygulama: "Bambu Studio'yu aç", "Ayarlar'ı aç", "krom'u aç", "vs code'u aç"...
- Sesten gelen yazım hataları tolere edilir ("bambo stüdyo" → Bambu Studio); bulamazsa öneri sunar.
- Liste `data/app_index.json`'da (1 gün); yeni kurulan uygulama bulunamazsa kendini yeniler.
- Kapatma nazik: uygulama "kaydedilsin mi?" diye sorabilir, zorla öldürülmez. JARVIS'in kendisine,
  Explorer'a ve sistem süreçlerine dokunmaz.
- Kapatmak için: `config.APP_DISCOVERY = False` (eski 15 uygulamalık liste).

## Hava durumu her şehir için (core/weather.py, `get_weather`)
- "Ankara'da yarın yağmur var mı" → gerçek veri (Open-Meteo, anahtarsız). Link vermez.
- Düzeltme: HUD her "hava" sorusunu yakalayıp hep İstanbul'u söylüyordu; başka şehir geçince artık beyin cevaplar.

## Hatırlatıcı ve zamanlayıcı (core/reminders.py, `set_reminder`, `manage_reminders`)
- "10 dakika sonra çayı hatırlat", "18:30'da toplantıyı hatırlat", "yarın 9'da ilacımı hatırlat".
- Zamanı gelince altyazı + ses. `data/reminders.json`'da durur; JARVIS kapalıyken kaçırılanlar açılışta söylenir.
- "Hatırlatıcılarımı listele", "çay hatırlatmasını iptal et".

## Ses ve medya (core/media.py, `media_control`)
- "Sesi %30 yap", "sesi kıs", "sonraki şarkı", "durdur" — Windows medya tuşlarıyla, her oynatıcıda çalışır.

## Beyin değiştirme (`set_brain`)
- "Claude ile cevap ver" / "GPT'ye geç" / "yerel modele dön". Anahtar yoksa HUD ayarlarına yönlendirir.
- Beyin artık hangi modelle cevap verdiğini biliyor ("hangi modelsin?" sorusuna doğru cevap).

## Daha akıllı araç seçimi (core/tool_registry.py)
- Yerel modele (qwen3:8b) 39 aracın hepsi yerine çekirdek + konuyla ilgili 6–8 araç gider → daha az
  şaşırma, daha hızlı cevap. Bulut beyinler hepsini görür. Kapatmak için `config.TOOL_FILTER = False`.
- Beyin her mesajda şu anki tarih/saati bilir.
- Hava/hatırlatıcı/medya isteklerinde gereksiz web ön araması yapılmaz.
- Yeni araç eklemek: `core/tools_v29.py`'deki gibi `@register(...)` — tek yer.

## Testler
`tests/test_v29.py` — 26 test. Tüm takım: yeni kırılan yok (önceden var olan 11 failure + 87 error aynı).
Canlı deneme (qwen3:8b): hava, uygulama açma, hatırlatıcı, ses, beyin değiştirme → doğru araç seçildi.
