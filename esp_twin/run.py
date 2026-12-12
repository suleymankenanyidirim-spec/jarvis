"""ESP Twin'i başlatır.

Kullanım:
    python run.py                 # boş pencere
    python run.py model.stl       # açılışta bir model yükler
"""

import sys

from esp_twin.ui.app import main

if __name__ == "__main__":
    sys.exit(main(sys.argv))
