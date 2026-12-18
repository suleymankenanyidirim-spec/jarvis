"""GitHub'daki testler yalnızca flask kurar: isteğe bağlı paket isteyen testler orada hata vermez, atlanır."""
import importlib
import unittest


def missing(*packages):
    out = []
    for name in packages:
        try:
            importlib.import_module(name)
        except ImportError:
            out.append(name)
    return out


def needs(*packages):
    lost = missing(*packages)
    return unittest.skipIf(lost, ", ".join(lost) + " kurulu değil")
