"""JARVIS v2.8 — açılış selamları (filmlerdeki klasik JARVIS tarzı).

Her açılışta saate göre bir selam + rastgele bir klasik JARVIS cümlesi söylenir.
Kendi cümlelerini eklemek istersen config_local.py içine:
    GREETING_EXTRA = ["Mark 42 hazır efendim.", "Kahveniz hazır değil ama ben hazırım."]
"""
import random
from datetime import datetime

TIME_OPENERS = {
    "sabah": ["Günaydın efendim.", "Günaydın efendim, umarım iyi uyudunuz."],
    "oglen": ["İyi günler efendim.", "Tekrar hoş geldiniz efendim."],
    "aksam": ["İyi akşamlar efendim.", "Eve hoş geldiniz efendim."],
    "gece": ["İyi geceler efendim. Yine geç saatlere kaldık.",
             "Gece yarısı mesaisi mi efendim? Ben hazırım."],
}

CLASSIC = [
    "Tüm sistemler çevrimiçi.",
    "Hizmetinizdeyim.",
    "JARVIS emrinizde.",
    "Ark reaktörü stabil, tüm sistemler hazır.",
    "Sizi tekrar görmek güzel.",
    "Bugün ne inşa ediyoruz?",
    "Sistem kontrolleri tamamlandı. Her şey yolunda görünüyor.",
    "Sizin için ne yapabilirim?",
    "Zırh protokolleri beklemede.",
    "Tüm modüller yüklendi, komutlarınızı bekliyorum.",
]


def part_of_day(hour):
    if 5 <= hour < 12:
        return "sabah"
    if 12 <= hour < 18:
        return "oglen"
    if 18 <= hour < 23:
        return "aksam"
    return "gece"


def greeting(now=None, rng=None, extra=None):
    """Saate uygun açılış + bir klasik cümle → 'Günaydın efendim. Tüm sistemler çevrimiçi.'"""
    now = now or datetime.now()
    rng = rng or random
    opener = rng.choice(TIME_OPENERS[part_of_day(now.hour)])
    pool = CLASSIC + list(extra or [])
    return f"{opener} {rng.choice(pool)}"
