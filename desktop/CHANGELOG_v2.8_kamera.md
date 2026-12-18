# JARVIS v2.8 — KAMERA, JESTLER, ZIRH HOLOGRAMI, BULUT BEYİN, SÜREKLİ ÖĞRENME

v2.7'nin kopyası üzerine kuruldu (`JARVIS_v2.7_sade_ekran` dokunulmadan duruyor).
Kurulum: `KUR_KAMERA.bat` (opencv + mediapipe + modeller). Modeller `vision/models/` içinde hazır.

## Kamera modu (M tuşu → ÇEKİRDEK / HALKA / **KAMERA**)
- Canlı görüntü hologram tonunda, el iskeleti parlayan çizgilerle, yüz köşe parantezli.
- Solda algılanan **jest**, sağda **yüz ifadesi** çubukları.
- Sesle de açılır: "kamerayı aç" → `camera_control` aracı.

### Jestler (vision/gestures.py)
| Jest | Nasıl | JARVIS |
|---|---|---|
| KALP | iki elle kalp (işaret uçları üstte, başparmaklar altta birleşik) | pembe atan kalp animasyonu + "ben de sizi" |
| BOZKURT | işaret + serçe dik, orta + yüzük başparmağa değiyor | turuncu dalgalar + kurt başı |
| ROCK | bozkurt gibi ama başparmak açık | dalga |
| BEĞENDİM | başparmak yukarı | yeşil tik |
| ZAFER | V işareti | ışık patlaması |
| TAMAM | OK işareti | yeşil dalga |
| KARE | iki elle "L" yapıp çerçeve | **masaüstü kontrol modu** aç/kapat |

### Masaüstü kontrolü (iki elle KARE)
işaret ucu = imleç · çimdik = tık · çimdik tut = sürükle · V + yukarı/aşağı = kaydır ·
açık el hızlı savur = Alt+Tab · yumruk 1 sn ya da tekrar KARE = çık.
Acil durdurma: fareyi ekranın bir köşesine götür (pyautogui FAILSAFE).

### Yüz ifadesi (vision/emotion.py)
GÜLÜYOR · MUTLU · ŞAŞKIN · ÜZGÜN · AĞLIYOR · KIZGIN · NÖTR — MediaPipe yüz "blendshape"
puanlarından. "Ağlıyor" gözyaşından değil yüz ifadesinden tahmin edilir. Üzgün/ağlıyor
görünürsen JARVIS en fazla 5 dakikada bir hatırını sorar. Duygu, beyne bağlam olarak gider.
Duygu değişimleri `data/duygu_gunlugu.jsonl` dosyasına yazılır (görüntü kaydedilmez).

## Zırh hologramı
- Gönderilen 15 sn'lik 360° zırh videosu `assets/hologram/zirh_360.mp4` → karelere bölünüp döngüde,
  siyah zemin saydam, dönen platform ve tarama çizgisiyle oynatılır.
- "Kaskın durumu ne?" / "zırh nasıl?" deyince (ya da **H** tuşu) hologram + sağda kask bağlantı
  durumu (WiFi / BT) çıkar. ESC ya da H ile kapanır. `helmet_control` aracına `durum` eklendi.

## Yapay zeka ayarları (ESC → sağ sütun)
- **ANA BEYİN**: YEREL (Ollama) · CLAUDE · GPT · GEMINI. Bulut hata verirse otomatik Ollama'ya döner.
  Araç kullanımı (uygulama açma, kask, tarayıcı…) bulut beyinlerde de çalışır.
- **API ANAHTARLARI**: GİR → CTRL+V ile yapıştır → ENTER kaydeder ve kısa bir denemeyle doğrular.
  `data/api_keys.json` içinde saklanır (git'e girmez). AI Konseyi ve Gemini ses de bu anahtarları kullanır.
- Model değiştirmek: `data/api_keys.json` → `"models": {"anthropic": "claude-opus-5-5"}`.

## Sürekli öğrenme (core/learner.py)
- 30 dakikada bir son konuşmalardan kalıcı bilgi çıkarıp hafızaya ekler (şifre/anahtar asla).
- Ne öğrendiği: `data/ogrenme_gunlugu.md`. Ayarlarda **ŞİMDİ ÖĞREN** düğmesi.
- `config.py`: `LEARNING_LOOP`, `LEARN_INTERVAL_MIN`.

## Yeni dosyalar
`vision/` (camera, gestures, emotion, desktop_control, models) · `interface/camera_hud.py` ·
`interface/hologram.py` · `core/events.py` · `core/providers.py` · `core/learner.py` ·
`tests/test_vision.py` (22 test) · `KUR_KAMERA.bat`

---

# v2.8.1 — KAMERA PANELİ, AÇILIŞ SELAMI, REFERANS GÖRSELLER

## Kamera artık mod değil, panel
- M tuşu yine yalnızca ÇEKİRDEK / HALKA arasında geçer; ana ekran hep aynı kalır.
- **"Kamerayı aç"** (sesle ya da T ile yazarak), **K** tuşu ya da Ayarlar → KAMERA: panel animasyonla açılır
  (önce yatay ışık çizgisi, sonra panel dikeyde açılır, görüntü ve yan paneller kayarak gelir).
- **"Kamerayı kapat"** / K diyene kadar açık kalır; kapanışta ters animasyonla kapanır ve kamera tamamen durur.
- Bu komutlar beyni beklemez, anında uygulanır ("Kamera açık efendim...").

## Her açılışta klasik JARVIS selamı
- Saate göre: "Günaydın efendim." / "İyi akşamlar efendim." / "İyi geceler efendim. Yine geç saatlere kaldık." …
- Ardından klasik bir cümle: "Tüm sistemler çevrimiçi.", "Hizmetinizdeyim.", "Ark reaktörü stabil…" (`core/greetings.py`).
- Kendi cümlelerin: `config_local.py` → `GREETING_EXTRA = ["..."]`. Kapatmak: `GREETING_ENABLED = False`.

## Açılış animasyonu
- Gönderilen ark reaktörü görseli hologram olarak döner halkaların ortasında belirir, solda sistem
  kontrolleri tek tek "HAZIR" olur, sonra "TÜM SİSTEMLER ÇEVRİMİÇİ" (5,5 sn). Kapatmak: `BOOT_ANIMATION = False`.

## Gönderilen görseller → `assets/referans/`
ark reaktörü (HUD + plan), MK42 kask tanılama, HUD eleman setleri, kask içi HUD, ESP32 OLED göz anahtarlık.
Kullanılanlar: ark reaktörü → açılış; MK42 kask tanılama → "kaskın durumu" hologram panelinin sağ altında.
Diğerleri ileride yeni animasyonlar için referans olarak duruyor.

## Düzeltmeler
- Normal (dinlenen) yüz sık sık "ÜZGÜN" okunuyordu: üzgün eşiği yükseltildi.
- JARVIS'in neden kapandığı artık `data/kapanis_gunlugu.txt` dosyasına yazılıyor (pencere kapatma, düğme, hata).
- Testler: 25 (vision) — hepsi geçiyor.

---

# v2.8.2 — MASAÜSTÜ LOGOSU, EKRANI GÖRME / BİLGİSAYAR KONTROLÜ, TÜM VÜCUT, GENİŞ KAMERA + 3B KÜP

## Masaüstü logosu (`interface/desktop_logo.py`)
- Sağ üstte küçük, her zaman üstte duran ark reaktörü logosu; JARVIS açılınca gelir, kapanınca kapanır.
- Sol tık: JARVIS penceresini öne getirir · sürükle: taşı (yeri `data/logo_konum.json`'a kaydedilir) ·
  sağ tık: kamera / geniş kamera / ekranıma bak / logoyu gizle.
- Durumu gösterir: beklerken mavi, dinlerken yeşil-mavi, düşünürken hızlı döner, konuşurken atar, kamera açıkken turuncu.
- Kapatmak: `DESKTOP_LOGO = False`.

## Bilgisayar kontrolü (`core/computer.py`) — yeni araçlar
- Görmeden (hemen çalışır): `list_windows`, `focus_window`, `keyboard_type`, `keyboard_press`, `mouse_click`, `save_screenshot`.
- Görerek (görsel model gerekir): `look_at_screen` ("ekranıma bak"), `computer_task` (bak → tıkla/yaz → tekrar bak,
  en fazla 15 adım, arka planda), `stop_computer_task`.
- Görsel model: Claude/GPT/Gemini anahtarı ya da yerel `ollama pull qwen2.5vl:7b` (`OLLAMA_VISION_MODEL`).
- Güvenlik: şifre/ödeme girmez; gönderme/satın alma/silme öncesi durup sorar; fareyi köşeye götürmek durdurur.

## Tüm vücut (`vision/body.py`, MediaPipe Pose)
- 33 noktalı iskelet; duruşlar: KOLLAR YUKARIDA, EL KALDIRDI, T-POZ, ELLER BELDE, EĞİLİYOR, AYAKTA.
- Yalnızca geniş kamerada çalışır (hız için).

## Geniş kamera (`"geniş kamerayı aç"` · G tuşu · logo menüsü)
- Tam ekran görüntü + vücut iskeleti + elle yönetilen 3B hologram (`vision/object3d.py`):
  - ÇİMDİK sürükle: taşı · İKİ EL ÇİMDİK: aç-kapa boyut, yatay açma genişlik, dikey açma yükseklik, ellerin açısı döndürme
  - AÇIK EL savur: çevir (ataletli) · V + yukarı/aşağı: köşeli ↔ yuvarlak · OK: sonraki şekil
    (KÜP → KÜRE → ELMAS → PİRAMİT → HALKA) · YUMRUK 1,2 sn: sıfırla
- Geniş modda çimdik nesne içindir; fareyle masaüstü kontrolü (KARE) bu modda kapalıdır.
- K: geniş moddan normal kamera paneline döner; G ya da "kamerayı kapat": kapatır.

## Düzeltme
- Yumrukla çıkış/sıfırlama zamanlayıcısı belirli durumda başlamıyordu (`or` hatası) — düzeltildi.
- Testler: `tests/test_v282.py` (11 yeni) — v2.8 testlerinin tamamı (36) geçiyor.

---

# v2.8.3 — YEREL GÖRSEL MODEL, DAHA GÜVENLİ BİLGİSAYAR AJANI, YENİ SESLER

## Ekranı görme (yerel, ücretsiz)
- `qwen2.5vl:7b` (6 GB) Ollama'ya kuruldu; anahtar gerekmeden "ekranıma bak" çalışıyor (ilk çağrı ~20 sn, sonra ~9 sn).

## Bilgisayar ajanı düzeltmeleri (`core/computer.py`)
- Yeni tek adımlık `open` eylemi: Başlat menüsünden uygulama açar, sonra pencerenin gerçekten açıldığını doğrular.
- Aynı adımı tekrar tekrar yapmaz (2 tekrarda durur); başarılı bir "aç" yinelenirse görevi bitmiş sayar.
- Bir pencere açılmadan/tıklanmadan yazı yazmaz; JARVIS'in kendi penceresine asla yazmaz/tuş basmaz.
- Not: 7B yerel model yavaş ve basit işlerde bile kararsız; tek uygulama açmak gibi işleri beyin zaten
  `open_application` ile doğrudan yapar. Karmaşık işler için Claude/GPT/Gemini anahtarı çok daha iyi sonuç verir.

## Sesler
- Ayarlara V4 (Ahmet yavaş/tok), V5 (Andrew çok dilli), V6 (Brian çok dilli) eklendi; tıklayınca dinletir, 1-6 tuşları.
- Karşılaştırma örnekleri: `ses_ornekleri/`.

---

# v2.8.4 — HAVA DURUMU VE SİSTEM PANELLERİ GERİ DÖNDÜ, AKILLANMA OTOMASYONU

Not: Hiçbir dosya silinmemişti; hava durumu/sensör panelleri v2.7 "sade ekran"da ekrandan kaldırılmıştı
(kodları `interface/eski/`). Şimdi yeni ekrana panel olarak geri geldiler.

## Ekran
- **Üst şerit** (hep açık, I ile gizle): solda saat + Türkçe tarih, sağda canlı animasyonlu hava ikonu + sıcaklık.
- **Hava paneli** ("hava nasıl?", "yarın yağmur var mı?", W): büyük animasyonlu ikon (dönen güneş ışınları,
  yağan yağmur/kar, şimşek), hissedilen sıcaklık, nem, rüzgâr, 3 günlük tahmin ve yağış ihtimali (open-meteo).
  JARVIS cevabı beyni beklemeden söyler ("Şu an İstanbul için 10 derece... Şemsiyenizi unutmayın.").
- **Sistem paneli** ("sistem durumu", S): işlemci/bellek/ekran kartı/sıcaklık göstergeleri, son 1 dk grafikleri,
  disk doluluğu, arka plan görevleri. ESC panelleri kapatır.

## Akıllanma otomasyonu (`core/learner.py`, `core/knowledge.py`)
1. **Bilgi deposu bağlandı**: `jarvis_bilgi_deposu/` içindeki tüm .md notlar (dersler, diller, tarih, profil…)
   her soruda aranır; ilgili bölüm beyne bağlam olarak gider. Yeni notlar otomatik dizinlenir.
2. **Hafıza**: konuşmalardan "Kullanıcı ..." bilgileri → kalıcı hafıza + `kullanici/jarvis_ogrendikleri.md`.
3. **Dersler**: "hayır yanlış", "öyle demedim" gibi düzeltmelerden ders çıkarır → `data/dersler.json`; her cevapta hatırlanır.
4. **Günlük araştırma**: projelerin/ilgi alanların için günde 2 konuya kadar internetten not → `ogrenilenler/`.
   JARVIS komutları ve günlük veriler (hava, haber, fiyat) konu seçilmez.
5. **JARVIS kapalıyken**: `ogren_arka_plan.py` + `KUR_OTOMASYON.bat` (her gün 03:00 ve oturum açılınca), `OTOMASYON_KALDIR.bat`.
- Ayarlar: `LEARNING_LOOP`, `LEARN_INTERVAL_MIN`, `LEARN_RESEARCH`, `BILGI_DEPOSU`. Testler: `tests/test_v284.py` (9).
