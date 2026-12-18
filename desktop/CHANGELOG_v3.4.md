# JARVIS v3.4 — AKILLI MODEL SEÇİMİ VE BÜTÇE SİGORTASI

Claude anahtarı yoksa JARVIS v3.3'teki gibi tamamen yerel çalışır.

## Hangi soruyu kim cevaplar (core/router.py)
| Seviye | Model | Ne zaman |
|---|---|---|
| YEREL | `qwen3:8b` | Varsayılan: sohbet, kısa sorular, araç komutları |
| HAIKU | `claude-haiku-5-5` | Kod, analiz, karşılaştırma, 400 karakterden uzun mesaj; "Haiku'ya sor", "daha akıllı düşün"; yerel model "emin değilim" derse |
| SONNET | `claude-sonnet-5-5` | "Derin düşün", "Sonnet'e sor" ve planlı görevler (günde 3) |

- Karar kurallarla verilir, bunun için ayrı model çağrılmaz.
- Planlı görevde planı ve sonucu Sonnet yazar, ara adımları Haiku yürütür; görev başına bir hak düşer.
- Sonnet hakkı bitince Haiku, Claude'a ulaşılamayınca yerel model cevaplar. Claude'u adıyla istediysen nedeni söylenir.
- Yerel model yanlışından emin de olabilir; o zaman soru kendiliğinden Haiku'ya gitmez. "Haiku'ya sor" de.
- Cevabı veren model HUD'da altyazının üstünde, telefonda cevabın altında yazar.

## Claude bağlantısı (core/claude.py)
- Resmi `anthropic` SDK'sı. Anahtar yalnızca `ANTHROPIC_API_KEY` ortam değişkeninden okunur (HUD → AYARLAR → YAPAY ZEKA'ya
  girilen anahtar açılışta bu değişkene yüklenir).
- Araçlar bulutta da aynı: `ToolManager.execute`, telefon kısıtı (`PHONE_ALLOWED_TOOLS`) aynen geçerli.
- Sistem istemi ve araç listesi önbelleğe alınır. Sonnet bir isteği reddederse sunucu yedek modelle yeniden dener.
- **Gizlilik:** Claude'a giden soruyla birlikte profil, ilgili hafıza kayıtları, bilgi deposundan bulunan parçalar ve son
  mesajlar da gider. Şifre, anahtar ve kimlik numarası geçen satırlar bağlamdan çıkarılır; sorunun kendisi olduğu gibi gider.
  İstemiyorsan `config_local.py` → `ROUTER_ENABLED = False`.

## Bütçe sigortası (core/spending.py)
- Her cevabın maliyeti (input, output, cache read, cache write) `data/harcama.json`'a yazılır.
- 200 TL'de ayda bir kez sesli uyarı. 250 TL'de ay sonuna kadar her şey yerel; elle seçilmiş GPT / Gemini beyni de durur.
- Sınır çağrıdan önce bakılır; son çağrı sınırı kendi bedeli kadar aşabilir.
- "Bu ay ne kadar harcadım?" → `get_spending` (telefondan da sorulabilir).
- GPT / Gemini harcaması ve ayrı çalışan Self-Heal aracı (`run.py`) bu sayaçta **yoktur**. Anthropic Console'da da
  bir harcama sınırı koyman önerilir.

## Değişen davranışlar
- Konsey, ekran görüşü ve "Claude ile cevap ver" artık aynı sayaçtan geçer ve Sonnet yerine Haiku kullanır.
- `ANTHROPIC_MODEL` ortam değişkeni PC sürümünde okunmaz; yerine `HAIKU_MODEL` ve `SONNET_MODEL` var.
- Ollama kapalıysa ya da model yüklü değilse ne yapılacağını söyleyen Türkçe hata gelir.

## Ayarlar (config.py)
`ROUTER_ENABLED`, `ROUTER_ESCALATE`, `ROUTER_LONG_TEXT`, `HAIKU_MODEL`, `SONNET_MODEL`, `HAIKU_EFFORT`, `SONNET_EFFORT`,
`HAIKU_MAX_TOKENS`, `SONNET_MAX_TOKENS`, `CLAUDE_TIMEOUT`, `SONNET_DAILY_LIMIT`, `BULUT_AYLIK_SINIR_TL`, `BULUT_UYARI_TL`,
`USD_TRY`, `CLAUDE_PRICES`

## Testler
- `tests/test_router_v34.py` (30) ve telefonda 1 yeni test; gerçek Claude çağrısı yapılmaz.
