"""Anlam araması için yerel gömme (embedding) — Ollama /api/embed, varsayılan model bge-m3 (v3.3).

Model yüklü değilse, Ollama kapalıysa ya da istek hata verirse `encode` sessizce None döner; hafıza o
zaman yalnızca kelime eşlemesiyle aranır. Her soruda boşuna beklememek için hatadan sonra bir süre
yeniden denenmez.

Model varsayılan olarak işlemcide çalışır (EMBED_ON_CPU): 8 GB ekran kartında qwen3:8b bellekten
atılmaz, sohbet yavaşlamaz.
"""
import math
import os
import sys
import threading
import time
from array import array
from operator import mul

MISSING_COOLDOWN = 600.0        # model yüklü değil: 10 dk sonra yeniden bak
ERROR_COOLDOWN = 60.0           # Ollama kapalı / zaman aşımı


def normalize(vector):
    """Birim uzunlukta float32 vektör; benzerlik böylece tek bir iç çarpımdır (numpy gerekmez)."""
    values = [float(v) for v in vector]
    length = math.sqrt(sum(map(mul, values, values)))
    if not length:
        raise ValueError("boş vektör")
    return array("f", [v / length for v in values])


def pack(vector):
    return vector.tobytes() if sys.byteorder == "little" else _swapped(vector).tobytes()


def unpack(blob):
    vector = array("f")
    vector.frombytes(blob)
    return vector if sys.byteorder == "little" else _swapped(vector)


def _swapped(vector):
    out = array("f", vector)
    out.byteswap()
    return out


def cosine(a, b):
    """Birim vektörlerin kosinüs benzerliği; boyutlar farklıysa (model değişmiş) 0."""
    if a is None or b is None or len(a) != len(b):
        return 0.0
    return sum(map(mul, a, b))


class Embedder:
    def __init__(self, url, model="bge-m3", on_cpu=True, timeout=8, post=None, clock=time.monotonic):
        self.url = url
        self.model = model
        self.on_cpu = on_cpu
        self.timeout = timeout
        if post is None:
            import requests
            post = requests.Session().post
        self._post = post
        self._clock = clock
        self._retry_at = 0.0
        self._lock = threading.Lock()
        self._last = (None, None)           # aynı soru art arda iki kez gömülmesin

    def available(self):
        return self._clock() >= self._retry_at

    def encode(self, texts, timeout=None):
        """Metin listesi -> vektör listesi; kullanılamıyorsa None."""
        texts = [str(t) for t in texts]
        if not texts or not self.available():
            return None
        payload = {"model": self.model, "input": texts, "truncate": True, "keep_alive": "30m"}
        if self.on_cpu:
            payload["options"] = {"num_gpu": 0}
        try:
            r = self._post(self.url, json=payload, timeout=timeout or self.timeout)
            if r.status_code == 404:
                self._retry_at = self._clock() + MISSING_COOLDOWN
                print(f"[HAFIZA] {self.model} yüklü değil, kelime araması kullanılıyor "
                      f"(kurmak için: ollama pull {self.model}).")
                return None
            r.raise_for_status()
            vectors = r.json().get("embeddings") or []
            if len(vectors) != len(texts):
                raise ValueError("beklenmeyen embedding cevabı")
            return [normalize(v) for v in vectors]
        except Exception as exc:
            self._retry_at = self._clock() + ERROR_COOLDOWN
            print("[HAFIZA] Anlam araması şu an kullanılamıyor, kelime araması sürüyor:", type(exc).__name__)
            return None

    def encode_one(self, text):
        with self._lock:
            if self._last[0] == text and self._last[1] is not None:
                return self._last[1]
        out = self.encode([text])
        if not out:
            return None
        with self._lock:
            self._last = (text, out[0])
        return out[0]


def from_config(cfg):
    """config -> Embedder ya da None (kapalı; testlerde JARVIS_NO_EMBED)."""
    if os.environ.get("JARVIS_NO_EMBED") or not cfg("MEMORY_SEMANTIC", True):
        return None
    url = str(cfg("OLLAMA_URL", "http://localhost:11434/api/chat")).split("/api")[0] + "/api/embed"
    return Embedder(url, model=cfg("EMBED_MODEL", "bge-m3"), on_cpu=cfg("EMBED_ON_CPU", True),
                    timeout=float(cfg("EMBED_TIMEOUT", 8)))
