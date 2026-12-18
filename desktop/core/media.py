"""JARVIS v2.9 — ses seviyesi ve medya kontrolü (Windows medya tuşları).

Klavyedeki medya tuşlarının aynısını basar; Spotify, YouTube, VLC vb. hepsiyle çalışır,
ek kurulum gerekmez (pyautogui zaten var). Windows'ta bir ses tuşu = %2.
Tam seviye ("sesi %30 yap"): önce sıfıra iner, sonra istenen seviyeye çıkar.
"""
STEP = 2            # bir ses tuşu = %2
KEYS = {"play_pause": "playpause", "next": "nexttrack", "previous": "prevtrack",
        "mute": "volumemute", "volume_up": "volumeup", "volume_down": "volumedown"}
SAID = {"play_pause": "Oynat/duraklat yapıldı.", "next": "Sonraki parçaya geçildi.",
        "previous": "Önceki parçaya dönüldü.", "mute": "Ses kapatıldı/açıldı."}


def _gui():
    import pyautogui
    pyautogui.PAUSE = 0.0
    return pyautogui


def control(action, level=None, amount=None, gui=None):
    action = str(action or "").strip().lower()
    g = gui or _gui()
    if action == "set_volume":
        if level is None:
            return "Hangi seviyeye ayarlayayım? 0 ile 100 arası söyleyin."
        level = max(0, min(100, int(round(float(level)))))
        g.press("volumedown", presses=100 // STEP)
        if level:
            g.press("volumeup", presses=int(round(level / STEP)))
        return f"Ses %{level} yapıldı."
    if action in ("volume_up", "volume_down"):
        amount = max(STEP, min(100, int(amount or 10)))
        g.press(KEYS[action], presses=max(1, amount // STEP))
        return f"Ses %{amount} {'açıldı' if action == 'volume_up' else 'kısıldı'}."
    if action in KEYS:
        g.press(KEYS[action])
        return SAID[action]
    return "Geçersiz medya komutu."
