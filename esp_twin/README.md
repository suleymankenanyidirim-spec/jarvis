# ESP Twin (MVP-0)

ESP32 projelerinin kodunu ve 3D modelini alıp yapay zeka ajanlarıyla simüle eden
dijital ikiz masaüstü uygulaması (Python + PySide6). Bu klasör JARVIS'ten bağımsızdır.

## Kurulum ve çalıştırma

```bash
cd esp_twin
python -m pip install -r requirements.txt   # Windows: KUR.bat
python run.py                               # Windows: BASLAT.bat
python run.py model.stl                     # açılışta model yükler
```

Python 3.10 veya üstü gerekir.

## MVP-0'da neler var

- **Dosya → Aç (Ctrl+O):** STL veya OBJ yükler (birim mm varsayılır).
- Yükleme arka planda yapılır, iptal edilebilir. Model 1 mm'den küçükse metre
  cinsinden olabileceği sorulur ve istenirse 1000 ile ölçeklenir.
- Model **parçalara** (kabuklara) ayrılır. Birbirine temas eden kapalı parçalar da
  ayrı kalır. Liste: üçgen sayısı, hacim (cm³, yalnız kapalı parçalarda), boyut, kapalı mı.
  Küçük parçalar (sınır kutusu köşegeni modelin köşegeninin %2'sinden küçük olanlar)
  tek satırda "Küçük parçalar (N)" olarak gruplanır; yüzde Ayarlar → Görünüm'den değişir
  (0 = gruplama yok).
- 3D görünümde tüm parçalar tek ağda, her parça ayrı renkte; listede seçilen parça
  sarıya boyanır, onay kutusuyla gizlenir.
- **Dosya → OBJ olarak dışa aktar (Ctrl+E):** her parça OBJ içinde ayrı nesne (`o Parça_1` ...).
- **Ayarlar (Ctrl+,):** model ajanı, elektronik ajanı ve denetçi ajan için ayrı sağlayıcı
  ve model (LiteLLM: Claude, OpenAI, Gemini, Ollama). Model adı elle de yazılabilir.
  "Bağlantıyı test et" kısa bir istek atar. API anahtarları işletim sisteminin anahtar
  zincirinde (keyring) durur, ayar dosyasına yazılmaz.

Ayar dosyası: Windows'ta `%LOCALAPPDATA%\ESPTwin\settings.json`.

## Henüz yok

STEP desteği, ajanların gerçek işi, ESP32 emülatörü (`core/emulator`) ve simülasyon
(`core/sim`: teori ve MuJoCo fizik modu) boş modül olarak duruyor.

## Klasör yapısı

```
esp_twin/
  core/model_loader/  yükleme, OBJ'ye dönüştürme, parça ayırma
  core/agents/        roller, sağlayıcılar, LiteLLM çağrısı
  core/settings.py    ayarlar (JSON)
  core/secrets.py     API anahtarları (keyring)
  core/emulator/      boş: ESP32 QEMU
  core/sim/           boş: teori + fizik
  ui/                 ana pencere, 3D görünüm, parça listesi, ayarlar
tests/
```

## Testler

```bash
cd esp_twin
python -m pytest            # ekransız ortamda 3D görünüm atlanır
xvfb-run -a python -m pytest   # Linux'ta 3D görünüm dahil
```
