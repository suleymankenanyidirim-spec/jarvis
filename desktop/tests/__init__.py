import os
os.environ.setdefault("JARVIS_NO_EMBED", "1")   # v3.3: testler gerçek Ollama'dan vektör istemesin
os.environ.setdefault("JARVIS_NO_CLOUD", "1")   # v3.2: testler bulut beyne (gerçek API) gitmesin
