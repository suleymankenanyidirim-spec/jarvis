"""JARVIS kapalıyken de akıllanması için günlük öğrenme turu (Windows Görev Zamanlayıcısı çalıştırır).

    py ogren_arka_plan.py          → bir tur: hafıza + dersler + günlük araştırma
    py ogren_arka_plan.py --zorla  → yeterli yeni konuşma olmasa da çalış

Kurulum: KUR_OTOMASYON.bat (her gün 03:00 ve oturum açıldıktan 10 dk sonra).
Kaldırma: OTOMASYON_KALDIR.bat
Sonuçlar: data/ogrenme_gunlugu.md · data/dersler.json · bilgi deposu/ogrenilenler/
"""
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)


def ollama_ready(timeout=90):
    """Ollama arka planda kalkmamış olabilir; birkaç kez dene, gerekirse başlat."""
    import subprocess
    import requests
    import config
    base = str(getattr(config, "OLLAMA_URL", "http://localhost:11434/api/chat")).split("/api")[0]
    started = False
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            requests.get(base + "/api/tags", timeout=3)
            return True
        except Exception:
            if not started:
                try:
                    subprocess.Popen(["ollama", "serve"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                except Exception:
                    pass
                started = True
            time.sleep(3)
    return False


def main():
    force = "--zorla" in sys.argv
    if "--bekle" in sys.argv:                 # oturum açılışında bilgisayar yavaşlamasın
        try:
            time.sleep(int(sys.argv[sys.argv.index("--bekle") + 1]))
        except (IndexError, ValueError):
            time.sleep(600)
    from core.paths import data_path
    log = data_path("ogrenme_gunlugu.md")
    try:
        from core import providers
        providers.apply_env()
        from core import providers as P
        if P.brain_provider() == "ollama" and not ollama_ready():
            raise RuntimeError("Ollama'ya ulaşılamadı")
        from core.brain import JarvisBrain
        from core.learner import LearningLoop
        import config
        brain = JarvisBrain()
        loop = LearningLoop(brain, research=getattr(config, "LEARN_RESEARCH", True))
        brain.keeper.run_pending()             # v3.3: bekleyen çıkarım, olay özeti, profil
        result = loop.run_once(force=force)
        print("[ÖĞRENME]", result)
        try:
            brain.shutdown()
        except Exception:
            pass
    except Exception as exc:
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"\n## {datetime.now():%Y-%m-%d %H:%M} (arka plan)\n- HATA: {exc}\n")
        print("[ÖĞRENME] hata:", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
