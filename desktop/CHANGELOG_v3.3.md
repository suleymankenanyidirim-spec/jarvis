# JARVIS v3.3 — KALICI HAFIZA

Tamamen yerel ve ücretsiz. v3.2'deki hiçbir özellik kaldırılmadı; `data/` ve `config_local.py` dokunulmadan kalır.

## Anlam araması (core/embedder.py, core/memory.py)
- Hafıza araması artık karma: kelime skoru + anlam benzerliği (Ollama `bge-m3`). "evcil hayvanım" sorusu "köpeği Pamuk" kaydını bulur.
- Kurulum: `ollama pull bge-m3` (~1,2 GB). Yüklü değilse ya da Ollama kapalıysa eski kelime araması aynen sürer.
- Model işlemcide çalışır (`EMBED_ON_CPU`), ekran kartındaki `qwen3:8b` bellekten atılmaz.

## Otomatik hafıza (core/memory_keeper.py)
- **Çıkarım:** bir oturum 2 dakika sessiz kalınca yerel model en fazla 5 kalıcı bilgi çıkarır. Aynı konudaki kayıt güncellenir
  (eski hali `memory_history` tablosunda kalır), kopya eklenmez. Sildiğin bilgi geri eklenmez.
- **Olay:** biten her gün, oturum başına tek satır: "13 Aralık 2026: …". "Dün ne konuştuk?" sorusunda kullanılır.
  İlk açılışta son 30 gün özetlenir.
- **Profil:** haftada bir en fazla 150 kelimelik kullanıcı profili yazılır, sistem isteminin başına girer. Bir bilgiyi
  unutturursan profil hemen silinir ve yeniden yazılır.
- Şifre, anahtar, kimlik, sağlık ve para bilgisi geçen mesajlar modele verilmez; sonuç da ayrıca süzülür. Süzgeç kelime
  kalıplarıyla çalışır, alışılmadık yazımları kaçırabilir. "Hatırla …" ile elle kaydettiklerin süzülmez.
- Bu işler yalnızca yerel modelle yapılır (bulut beyin seçili olsa bile) ve konuşma sürerken modeli bekletmez.
- 30 dakikalık öğrenme döngüsünün hafıza adımı buraya taşındı; dersler ve araştırma aynen sürer.

## Veritabanı (şema 4)
- `memories`: `kind` (kisi / proje / tercih / olay / genel), `source` (elle / otomatik), `embedding`, `updated_at`.
  Eski kayıtlar korunur ve "genel, elle" sayılır.

## Telefon
- `/api/memories` geriye uyumlu: yeni alanlar isteğe bağlı; eski uygulama çalışmaya devam eder.
- AYAR → HAFIZA: otomatik kayıtlarda **OTOMATİK**, ayrıca KİŞİ / PROJE / TERCİH / OLAY etiketi.

## Ayarlar (config.py)
`MEMORY_SEMANTIC`, `EMBED_MODEL`, `EMBED_ON_CPU`, `EMBED_TIMEOUT`, `MEMORY_AUTO_EXTRACT`, `MEMORY_IDLE_SECONDS`,
`MEMORY_PROFILE`, `MEMORY_PROFILE_DAYS`, `MEMORY_EVENTS`, `MEMORY_EVENT_DAYS`

## Testler
- `tests/test_memory_v33.py` (26) ve telefonda 1 yeni test. Ollama çağrıları sahte cevaplarla sınanır.
