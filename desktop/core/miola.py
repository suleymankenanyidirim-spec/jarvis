"""EAE Miola panel istemcisi (v3.3): panelin yerel WebSocket API'si (ws://<panel>:8887, JSON).

Protokol panelin kendi web arayüzünden çıkarıldı:
  giriş   → {"method": "login", "data": {"version": "1", "username": ..., "password": ...}}
  istek   → {"method": <ad>, "data": {"token": <jeton>, "payload": <veri>}}
  cevap   ← {"method": <ad>, "response": {"data": ..., "message": ...}}  ya da  {"method": <ad>, "error": {...}}

GÜVENLİK: aynı bağlantı paneli yeniden başlatma, cihaz/oda silme, ağ ayarı değiştirme gibi komutları da kabul eder.
Bu istemci yalnızca ALLOWED_METHODS içindekileri gönderir; geri kalan her şey burada reddedilir.
Şifre hiçbir yere yazılmaz/loglanmaz.
"""
import base64
import json
import os
import socket
import struct
import time

READ_METHODS = frozenset({
    "getRooms", "getAccessories", "getScenes", "getSections", "getWidgets", "getMenuItems", "getDrivers",
})
CONTROL_METHODS = frozenset()   # kontrol komutu doğrulanana kadar boş
ALLOWED_METHODS = READ_METHODS | CONTROL_METHODS | {"login"}


class MiolaError(Exception):
    pass


class MiolaClient:
    def __init__(self, host, username, password, port=8887, timeout=8.0):
        self.host, self.port, self.timeout = host, int(port), float(timeout)
        self._user, self._pw = username, password
        self.sock = None
        self.token = None
        self.brand = None
        self._buf = b""

    # ------------------------------------------------------------ WebSocket
    def _connect(self):
        s = socket.create_connection((self.host, self.port), timeout=self.timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET / HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nOrigin: http://%s\r\n\r\n"
               % (self.host, self.port, key, self.host))
        s.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = s.recv(1024)
            if not chunk:
                raise MiolaError("panel bağlantıyı kapattı")
            head += chunk
        head, self._buf = head.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            s.close()
            raise MiolaError("panel WebSocket kabul etmedi")
        self.sock = s

    def _recv_exact(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise MiolaError("panel bağlantıyı kapattı")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _send_frame(self, payload, opcode=0x1):
        data = payload if isinstance(payload, bytes) else payload.encode("utf-8")
        n = len(data)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recv_message(self):
        parts = []
        while True:
            b1, b2 = self._recv_exact(2)
            fin, opcode = b1 & 0x80, b1 & 0x0F
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._recv_exact(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if b2 & 0x80 else None
            data = self._recv_exact(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x9:            # ping → pong
                self._send_frame(data, 0xA)
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x8:
                raise MiolaError("panel bağlantıyı kapattı")
            parts.append(data)
            if fin:
                return b"".join(parts).decode("utf-8", "replace")

    # ------------------------------------------------------------ API
    def _request(self, method, data):
        if method not in ALLOWED_METHODS:
            raise MiolaError("izin verilmeyen panel komutu: %s" % method)
        self._send_frame(json.dumps({"method": method, "data": data}, ensure_ascii=False))
        end = time.time() + self.timeout
        while time.time() < end:
            raw = self._recv_message()
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if isinstance(msg, dict) and "brand" in msg and "method" not in msg:
                self.brand = msg.get("brand")
                continue
            if not isinstance(msg, dict) or msg.get("method") != method:
                continue             # panelin kendiliğinden yolladığı başka olaylar
            if msg.get("error"):
                err = msg["error"]
                raise MiolaError(err.get("description") if isinstance(err, dict) else str(err))
            return (msg.get("response") or {}).get("data")
        raise MiolaError("panel %s isteğine cevap vermedi" % method)

    def login(self):
        if self.sock is None:
            self._connect()
        data = self._request("login", {"version": "1", "username": self._user, "password": self._pw})
        self.token = (data or {}).get("token")
        if not self.token:
            raise MiolaError("giriş başarısız")
        return {k: v for k, v in (data or {}).items() if k != "token"}

    def call(self, method, payload=None):
        if self.token is None:
            self.login()
        data = {"token": self.token}
        if payload is not None:
            data["payload"] = payload
        return self._request(method, data)

    def close(self):
        if self.sock is not None:
            try:
                self._send_frame(b"", 0x8)
            except OSError:
                pass
            self.sock.close()
        self.sock, self.token = None, None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def from_config():
    import config
    host = str(getattr(config, "MIOLA_HOST", "") or "").strip()
    user = str(getattr(config, "MIOLA_USER", "") or "").strip()   # kopyala-yapıştır boşlukları
    pw = getattr(config, "MIOLA_PASSWORD", "")
    if not (host and user and pw):
        return None
    return MiolaClient(host, user, pw, port=getattr(config, "MIOLA_PORT", 8887))
