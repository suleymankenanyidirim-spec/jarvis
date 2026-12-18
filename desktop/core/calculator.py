"""Güvenli hesap makinesi (v3.5). eval kullanılmaz: ifade ast ile ayrıştırılır, yalnızca izinli işlemler yürütülür.

    "1.250,50 * 3"   "200'ün %15'i"   "150 + %20"   "karekök(2)"   "5 km kaç m"   "100 f -> c"
"""
import ast
import math
import operator
import re

from core.turkish import fold

MAX_CHARS = 200
UNREADABLE = "İfadeyi anlayamadım; yalnızca sayı, işlem, yüzde ve birim yazılabilir."
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
_FUNCS = {"sqrt": math.sqrt, "karekok": math.sqrt, "abs": abs, "mutlak": abs, "round": round, "yuvarla": round,
          "min": min, "max": max, "log": math.log10, "ln": math.log, "exp": math.exp,
          # açılar derece cinsinden
          "sin": lambda x: math.sin(math.radians(x)), "cos": lambda x: math.cos(math.radians(x)),
          "tan": lambda x: math.tan(math.radians(x))}
_NAMES = {"pi": math.pi, "e": math.e}

# tür -> {birim: temel birime çarpan}
_TABLES = {
    "uzunluk": {"mm": .001, "cm": .01, "santim": .01, "santimetre": .01, "m": 1, "metre": 1, "km": 1000,
                "kilometre": 1000, "inç": .0254, "inch": .0254, "ft": .3048, "fit": .3048, "yard": .9144,
                "mil": 1609.344},
    "ağırlık": {"mg": 1e-6, "g": .001, "gr": .001, "gram": .001, "kg": 1, "kilo": 1, "kilogram": 1, "ton": 1000,
                "lb": .45359237, "pound": .45359237, "oz": .028349523125, "ons": .028349523125},
    "süre": {"ms": .001, "sn": 1, "saniye": 1, "dk": 60, "dakika": 60, "sa": 3600, "saat": 3600, "gün": 86400,
             "hafta": 604800},
    "hacim": {"ml": .001, "cl": .01, "l": 1, "lt": 1, "litre": 1, "m3": 1000, "galon": 3.785411784},
    "alan": {"cm2": 1e-4, "m2": 1, "metrekare": 1, "dönüm": 1000, "dekar": 1000, "hektar": 1e4, "km2": 1e6},
    "hız": {"m/s": 1, "km/s": 1000, "km/sa": 1 / 3.6, "km/h": 1 / 3.6, "kmh": 1 / 3.6, "mph": .44704},
    "veri": {"kb": 1, "mb": 1024, "gb": 1024 ** 2, "tb": 1024 ** 3},
    "enerji": {"j": 1, "kj": 1000, "cal": 4.184, "kcal": 4184, "wh": 3600, "kwh": 3.6e6},
    "akım": {"ma": .001, "a": 1, "amper": 1},
    "gerilim": {"mv": .001, "v": 1, "volt": 1},
    "güç": {"w": 1, "watt": 1, "kw": 1000, "hp": 745.699872, "beygir": 735.49875},
}
_UNITS = {fold(unit): (kind, factor) for kind, table in _TABLES.items() for unit, factor in table.items()}
_TEMPS = {"c": "c", "°c": "c", "derece": "c", "santigrat": "c", "f": "f", "°f": "f", "fahrenhayt": "f",
          "fahrenheit": "f", "k": "k", "kelvin": "k"}
_UNIT = "|".join(sorted(map(re.escape, [*_UNITS, *_TEMPS]), key=len, reverse=True))
_CONVERT_RE = re.compile(rf"^(.+?)\s*({_UNIT})\s*(?:\bkaç\b|->|→|=|\bto\b|\bin\b)\s*({_UNIT})(?:\s*(?:eder|yapar))?$")
_MEASURE_RE = re.compile(rf"^(.+?)\s*({_UNIT})$")


class CalcError(ValueError):
    """Mesajı kullanıcıya söylenebilir."""


def _numbers(text):
    """Türkçe yazım -> Python: "1.250,50" -> 1250.50, "3,5" -> 3.5, "1.250" -> 1250 ("0.125" ondalık kalır)."""
    def fix(m):
        raw = m.group(0)
        if "," in raw:
            return raw.replace(".", "").replace(",", ".")
        return raw.replace(".", "") if re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+", raw) else raw
    return re.sub(r"\d+(?:\.\d+)*(?:,\d+)?", fix, text)


def _prepare(text):
    low = fold(text).strip().rstrip("?=").strip()
    for old, new in (("karekök", "karekok"), ("×", "*"), ("÷", "/"), ("^", "**"), ("−", "-")):
        low = low.replace(old, new)
    low = _numbers(low)
    low = re.sub(r"(?<=[\d)])\s*x\s*(?=[\d(])", "*", low).replace(";", ",")
    low = re.sub(r"\byüzde\s*(?=\d)", "%", low)
    number, suffix = r"\d+(?:\.\d+)?", r"(?:['’][a-zçğöşü]+)?"
    # "200'ün %15'i" / "200 %15" -> 200*yuzde(15); "17 % 5" ve "17%5" kalan işlemidir
    low = re.sub(rf"({number}|\))(?:['’][a-zçğöşü]+\s*|\s+)%({number}){suffix}", r"\1*yuzde(\2)", low)
    low = re.sub(rf"(^|[-+*/(,])\s*%({number}){suffix}", r"\1yuzde(\2)", low)
    return re.sub(rf"({number})%(?!\s*[\d(])", r"yuzde(\1)", low)


def _percent(node):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "yuzde" and node.args:
        return _eval(node.args[0]) / 100
    return None


def _power(left, right):
    if abs(right) > 1000 or (abs(left) > 1 and math.log10(abs(left)) * right > 300):
        raise CalcError("Sonuç çok büyük.")
    return left ** right


def _eval(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id in _NAMES:
        return _NAMES[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    share = _percent(node)
    if share is not None:
        return share
    if isinstance(node, ast.BinOp):
        left, share = _eval(node.left), _percent(node.right)
        if share is not None and isinstance(node.op, ast.Add):          # 150 + %20 = 180
            return left * (1 + share)
        if share is not None and isinstance(node.op, ast.Sub):
            return left * (1 - share)
        right = _eval(node.right)
        if isinstance(node.op, ast.Pow):
            return _power(left, right)
        if type(node.op) in _OPS:
            return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise CalcError(UNREADABLE)


def evaluate(text):
    """İfadenin sayısal sonucu; hata varsa CalcError (Türkçe)."""
    if len(str(text or "")) > MAX_CHARS:
        raise CalcError("İfade çok uzun.")
    try:
        value = _eval(ast.parse(_prepare(text), mode="eval").body)
        if isinstance(value, complex) or not math.isfinite(value):
            raise CalcError("Sonuç gerçek bir sayı değil.")
        return value
    except CalcError:
        raise
    except ZeroDivisionError:
        raise CalcError("Sıfıra bölünemez.") from None
    except OverflowError:
        raise CalcError("Sonuç çok büyük.") from None
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
        raise CalcError(UNREADABLE) from None


def number_text(value):
    """1234567.5 -> "1.234.567,5"."""
    if value and (abs(value) >= 1e15 or abs(value) < 1e-6):
        return f"{float(value):.6g}".replace(".", ",")
    text = f"{round(value, 6):,.6f}".rstrip("0").rstrip(".")
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def convert(value, source, target):
    a, b = fold(source).strip(), fold(target).strip()
    if a in _TEMPS and b in _TEMPS:
        a, b = _TEMPS[a], _TEMPS[b]
        celsius = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[a]
        return {"c": celsius, "f": celsius * 9 / 5 + 32, "k": celsius + 273.15}[b]
    for unit in (a, b):
        if unit not in _UNITS and unit not in _TEMPS:
            raise CalcError(f"Bu birimi bilmiyorum: {unit}")
    if a in _TEMPS or b in _TEMPS or _UNITS[a][0] != _UNITS[b][0]:
        raise CalcError(f"{source} ile {target} birbirine çevrilemez.")
    return value * _UNITS[a][1] / _UNITS[b][1]


_ASK_RE = re.compile(r"\b(?:kaç(?:tir)?|hesapla|ne kadar|sonucu ne(?:dir)?)\b")
_FILLER_RE = re.compile(r"\b(?:jarvis|lütfen|bana|acaba|hesapla|ne kadar|sonucu ne(?:dir)?|eder|yapar|kaçtir)\b")
_WORD_OPS = (("kere", "*"), ("çarpi", "*"), ("bölü", "/"), ("arti", "+"), ("eksi", "-"))


def direct(text):
    """Yalnızca hesaptan ibaret soru ("347 kere 29 kaç eder") -> sonuç; değilse None (modele gider)."""
    low = fold(text)
    if len(low) > 80 or not _ASK_RE.search(low) or not re.search(r"\d", low):
        return None
    low = _FILLER_RE.sub(" ", low)
    low = re.sub(r"(?<=\d)\s*(?:tl|lira)((?:n[ıi]n)?)\b", lambda m: "'nin" if m.group(1) else "", low)
    for word, sign in _WORD_OPS:
        low = re.sub(rf"(?<=[\d)])\s*{word}\s*(?=[\d(])", f" {sign} ", low)
    low = " ".join(low.strip(" ?.,!=").split())
    if not _CONVERT_RE.match(low):
        low = re.sub(r"\s*\bkaç$", "", low)
        if not re.search(r"[-+*/x×÷^%]|yüzde|karekök", low):
            return None
    try:
        return calculate(low)
    except CalcError:
        return None


def calculate(expression, to_unit=None):
    """Kullanıcıya söylenecek sonuç: "5 km = 5.000 m"."""
    text = str(expression or "").strip()
    if len(text) > MAX_CHARS:
        raise CalcError("İfade çok uzun.")
    low = fold(text).rstrip("? ")
    m = _CONVERT_RE.match(low)
    if m:
        source, target = m.group(2), m.group(3)
    elif to_unit:
        m = _MEASURE_RE.match(low)
        if not m:
            raise CalcError("Çevirmek için birimli bir değer yaz; örneğin '5 km'.")
        source, target = m.group(2), fold(to_unit).strip()
    else:
        return f"{text.rstrip('?= ')} = {number_text(evaluate(text))}"
    value = evaluate(m.group(1))
    return f"{number_text(value)} {source} = {number_text(convert(value, source, target))} {target}"
