# JARVIS v3.5 — ARAÇLAR

## Yeni araçlar (core/tools_v35.py)
| Araç | Ne yapar | Örnek | Telefondan |
|---|---|---|---|
| `get_time` | İstanbul saati, tarih, gün, kaç gün kaldı | "Yılbaşına kaç gün kaldı?" | açık |
| `set_timer` | Geri sayım | "10 dakikalık zamanlayıcı kur" | açık |
| `calculate` | Hesap, yüzde, birim | "347 kere 29 kaç eder", "5 km kaç metre" | açık |
| `find_file` | Ada göre dosya arar | "Fizik raporunu bul" | açık |
| `read_file` | Dosyayı okur, JARVIS özetler | "tez.pdf dosyasını özetle" | **kapalı** |
| `device_control` | WiFi cihazına izinli komut | "Masa lambasını aç" | **kapalı** |
| `device_status` | Cihazların durumu | "Cihazların durumu ne?" | açık |

Kapalı olanları telefondan kullanmak için adını `config_local.py`'deki `PHONE_ALLOWED_TOOLS` listesine ekle.

## Saat ve hatırlatma
- Saat bilgisayarın ayarından bağımsız, her zaman Europe/Istanbul; her istekte modele güncel tarih ve saat verilir.
- Dini bayramların tarihi her yıl değiştiği için bilinmez; "20 Mart'a kaç gün kaldı" gibi tarihle sor.
- Süre dolunca JARVIS konuşur ve telefona mevcut görev bildirimiyle haber gider ("JARVIS hatırlatıyor").
  Bildirimi telefon PC'den sorarak alır: uygulama PC'ye bağlı değilken bildirim gelmez.
- PC kapanıp açılınca kayıtlı olanlar geri yüklenir; kaçırılanlar açılışta söylenir, 12 saatten eskiler atlanır.
- Hatırlatıcı artık "yarın 9", "bugün 20:15" biçimini de anlar; geçmiş bir zaman kabul edilmez.

## Hesap (core/calculator.py)
- `eval` kullanılmaz: ifade `ast` ile ayrıştırılır, yalnızca izinli işlemler çalışır; dev üsler reddedilir.
- Yalnızca hesaptan ibaret sorular modele hiç gitmeden cevaplanır. Döviz çevrilmez.

## Dosyalar (core/files.py)
- Yalnızca Masaüstü, Belgeler, İndirilenler ve `KNOWLEDGE_DIR`. Şifre ve ayar dosyaları listelenmez, okunmaz.
- **Düzeltme:** OneDrive'a taşınmış Masaüstü / Belgeler artık bulunuyor; `open_file` ve `open_folder` da bunu kullanıyor.
- `open_file` artık yalnızca dosya adıyla da açar; birden fazla dosya uyarsa hangisi olduğunu sorar.
- Word ve Excel dosyaları bulunur ve açılır ama okunamaz (okunabilen: PDF, metin, csv, kod).
- **Gizlilik:** soru Claude'a gittiyse okunan dosyanın metni de Claude'a gider (şifreler maskelenir).

## Cihazlar (core/devices.py)
- `cihazlar.ornek.json`'u `data/cihazlar.json` olarak kopyala; cihazın adını, yerel IP'sini ve izinli komutlarını yaz.
- Listede olmayan komut gönderilmez; yerel ağ dışındaki adrese istek atılmaz. Kask eskisi gibi çalışır, ayrıca
  config'te ayarlıysa cihaz listesinde "kask" adıyla görünür.
- ESP32 örneği: `JARVIS_Cihaz_Ornek/` (`/cmd?c=KOMUT`, `/durum`). WiFi bilgileri `wifi_ayarlar.h`'de, git'e girmez.
- Cihaz adreslerinde şifre yoktur: aynı WiFi'deki herkes kullanabilir.

## Ayarlar (config.py)
`READ_FILE_MAX_CHARS` (8000), `DEVICE_TIMEOUT` (3)

## Testler
- `tests/test_tools_v35.py` (26) ve telefonda 1 yeni test; gerçek cihaza, Ollama'ya ya da kullanıcı klasörüne dokunulmaz.
