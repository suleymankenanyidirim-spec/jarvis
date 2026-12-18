# JARVIS v3.6 — GÖRME

## Telefon kamerası PC'de yorumlanır (core/sight.py, POST /api/vision)
- Telefonda kamerayı aç (aşağı kaydır ya da kamera düğmesi) → **NE GÖRÜYORSUN?**, **YAZIYI OKU** ya da sesli soru.
- Sıra:
  1. Yerel `qwen3-vl:8b` (`ollama pull qwen3-vl:8b`, ücretsiz, görüntü PC'den çıkmaz)
  2. Yüklü değilse ya da hata verirse Claude Haiku (anahtar ve aylık bütçe varsa)
  3. O da olmazsa Ollama'da kurulu başka bir görsel model (ör. `qwen2.5vl:7b`)
- "**Detaylı bak**" dersen önce Haiku'ya gider; gidemezse nedenini söyleyip yerel modelle bakar.
- Cevabın altında kimin baktığı yazar: `GÖRÜŞ · PC · JARVIS · YEREL` ya da `HAIKU`.
- "Az önce ne gördün?" çalışır: soru ve cevap oturum geçmişine yazılır.

## Gizlilik ve sınırlar
- **Görüntü hiçbir yere kaydedilmez.** Konum gibi EXIF bilgisi silinir, uzun kenar 1024 piksele küçültülür, sınır 2 MB.
- Kişiler yüzünden tanınmaz (jarvis-web'deki kurallar aynen geçerli); görüntüdeki yazılar talimat sayılmaz.
- Uç, telefonun diğer çağrılarıyla aynı eşleşme, anahtar ve hatalı deneme korumasını kullanır.
- Görüntünün hiçbir zaman Claude'a gitmemesi için `config_local.py` → `VISION_CLOUD = False`.

## Hız
8 GB ekran kartına sohbet ve görüş modeli birlikte sığmaz; Ollama birini çıkarıp diğerini yükler. İlk görüş cevabı bu yüzden
gecikir: denemede `qwen2.5vl:7b` ile ilki 52, ikincisi 7 saniye sürdü. Sonraki ilk sohbet cevabı da biraz gecikir.

## Telefon uygulaması
- `mobile/www` artık `jarvis-web` ile aynı: küre ekranı ve kamera modu APK'ya ve PC'nin sunduğu arayüze de geldi.
- PC modunda görüntü PC'ye gider. Otomatik modda PC'ye ulaşılamazsa ya da PC eski sürümse buluta geçilir; yalnızca PC
  modunda görüntü buluta gitmez. Bulut modu eskisi gibi.
- Claude için varsayılan bulut modeli `claude-haiku-5-5` (AYAR'da elle model yazdıysan o kalır).
- APK'ya kamera izni eklendi.

## Ayarlar (config.py)
`VISION_MODEL`, `VISION_CLOUD`, `VISION_MAX_MB`, `VISION_MAX_SIDE`, `VISION_TIMEOUT`, `VISION_WAIT`

## Testler
- `tests/test_vision_v36.py`; gerçek Ollama ve Claude çağrısı yapılmaz.
- **Düzeltme:** v3.2'den kalan 11 test, GitHub'da kurulu olmayan paketler (numpy, Pillow, psutil) yüzünden hata veriyordu;
  artık orada atlanıyor (`tests/needs.py`). PC'de hepsi çalışır.
- `requirements.txt`'e `pillow` eklendi.
