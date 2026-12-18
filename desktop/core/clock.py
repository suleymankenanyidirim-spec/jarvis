"""Saat ve tarih (v3.5): her zaman Europe/Istanbul; "X'e kaç gün kaldı" hesabı."""
import re
from datetime import date, datetime, timedelta, timezone

from core.turkish import fold

try:
    from zoneinfo import ZoneInfo
    ISTANBUL = ZoneInfo("Europe/Istanbul")
except Exception:                       # Windows'ta tzdata kurulu olmayabilir; Türkiye 2016'dan beri sabit UTC+3
    ISTANBUL = timezone(timedelta(hours=3), "Europe/Istanbul")

_MONTHS = ("ocak", "şubat", "mart", "nisan", "mayis", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasim", "aralik")
# Her yıl aynı güne gelenler. Dini bayramların tarihi değiştiği için burada yok; tarih verilmeli.
_FIXED = {"yilbaşi": (1, 1), "yeni yil": (1, 1), "sevgililer günü": (14, 2), "kadinlar günü": (8, 3),
          "çocuk bayrami": (23, 4), "ulusal egemenlik": (23, 4), "işçi bayrami": (1, 5), "gençlik": (19, 5),
          "zafer bayrami": (30, 8), "cumhuriyet bayrami": (29, 10), "öğretmenler günü": (24, 11)}


def now():
    return datetime.now(ISTANBUL)


def parse_day(text, today):
    """"29 Ekim", "1 Ocak 2027", "2027-01-01", "01.01.2027", "yılbaşı" -> date. Yıl yoksa sıradaki."""
    low = " ".join(fold(text).replace("'", " ").replace("’", " ").split())
    day = month = year = None
    iso = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", low)
    dotted = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", low)
    named = re.search(r"\b(\d{1,2}) (" + "|".join(_MONTHS) + r")\w*(?: (\d{4}))?", low)
    if iso:
        year, month, day = (int(x) for x in iso.groups())
    elif dotted:
        day, month, year = (int(x) for x in dotted.groups())
    elif named:
        day, month, year = int(named[1]), _MONTHS.index(named[2]) + 1, int(named[3]) if named[3] else None
    else:
        day, month = next((v for k, v in _FIXED.items() if k in low), (None, None))
    if day is None:
        raise ValueError(f"Tarihi anlayamadım: '{text}'. '29 Ekim' ya da '2027-01-01' gibi yaz.")
    for y in [year] if year else range(today.year, today.year + 9):     # 29 Şubat: sonraki artık yıla kadar
        try:
            found = date(y, month, day)
        except ValueError:
            continue
        if year or found >= today:
            return found
    raise ValueError(f"Böyle bir gün yok: '{text}'.")


def describe(until=None, moment=None):
    from core.reminders import DAYS, MONTHS, now_text
    moment = moment or now()
    text = f"Şu an {now_text(moment)} (İstanbul)."
    if not str(until or "").strip():
        return text
    target = parse_day(until, moment.date())
    left = (target - moment.date()).days
    name = f"{target.day} {MONTHS[target.month - 1]} {target.year} {DAYS[target.weekday()]}"
    if left == 0:
        return f"{text} {name} bugün."
    return f"{text} {name} gününe {left} gün kaldı." if left > 0 else f"{text} {name} {-left} gün önceydi."
