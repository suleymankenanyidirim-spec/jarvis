"""v2.8.4: bilgi deposu, dersler, araştırma ve hava/sistem panelleri testleri."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from tests.needs import needs


class KnowledgeTests(unittest.TestCase):
    """v3.2: öğrenme döngüsü notlarını C:\\JARVIS hattının bilgi deposuna kb() köprüsüyle yazar."""

    def setUp(self):
        from core import knowledge as K
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "kb" / "fizik").mkdir(parents=True)
        (root / "kb" / "fizik" / "fizik.md").write_text(
            "# Fizik\n\n## Newton'un hareket yasaları\nKuvvet kütle çarpı ivmedir: F = m·a.\n", encoding="utf-8")
        self.view = K._LearnerView(K.KnowledgeBase(root / "kb", index_path=root / "idx.db", refresh_seconds=0))

    def tearDown(self):
        self.tmp.cleanup()

    def test_context_finds_relevant_note(self):
        self.assertIn("Newton", self.view.context("Newton hareket yasası nedir"))

    def test_write_note_is_searchable(self):
        path = self.view.write_note("ogrenilenler", "2026-11-26_kuantum", "# Kuantum dolanıklık\nİki parçacık bağlıdır.\n")
        self.assertTrue(path.exists())
        self.assertEqual(path.parent.name, "ogrenilenler")
        self.assertIn("parçacık", self.view.context("kuantum dolanıklık"))


class LessonTests(unittest.TestCase):
    def test_correction_pairs(self):
        from core.learner import correction_pairs
        rows = [(1, "user", "kaskı aç"), (2, "assistant", "Hava 10 derece."),
                (3, "user", "hayır kaskı açmanı istedim"), (4, "assistant", "Tamam."), (5, "user", "teşekkürler")]
        pairs = correction_pairs(rows)
        self.assertEqual(len(pairs), 1)
        self.assertIn("Hava", pairs[0][0])

    def test_learn_lessons_saves_and_dedupes(self):
        from core import learner as L
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(L, "data_path", lambda *p: Path(d).joinpath(*p)):
                brain = mock.Mock()
                brain.plain_chat.return_value = '["Kullanıcı kaskı açmamı istediğinde helmet_control kullan."]'
                loop = L.LearningLoop(brain)
                rows = [(1, "assistant", "Hava güzel."), (2, "user", "hayır yanlış anladın")]
                self.assertEqual(len(loop.learn_lessons(rows)), 1)
                self.assertEqual(loop.learn_lessons(rows), [])          # aynı ders tekrar eklenmez
                self.assertIn("helmet_control", L.lessons_text())

    def test_parse_list_filters_secrets(self):
        from core.learner import parse_list
        out = parse_list('["Kullanıcı Godot kullanıyor.", "API key sk-123", "x"]')
        self.assertEqual(out, ["Kullanıcı Godot kullanıyor."])


class ResearchTests(unittest.TestCase):
    def test_research_once_per_day_writes_note(self):
        from core import knowledge as K
        from core import learner as L
        with tempfile.TemporaryDirectory() as d:
            kbase = K._LearnerView(K.KnowledgeBase(Path(d) / "kb", index_path=Path(d) / "idx.db"))
            brain = mock.Mock()
            brain.plain_chat.side_effect = ['["ESP32 OLED animasyon"]', "- OLED için U8g2 kullanılır (github.com)"]
            brain.tools.web.available = True
            brain.tools.web.search.return_value = ([{"title": "U8g2", "url": "https://github.com/x",
                                                    "body": "lib", "host": "github.com"}], None)
            brain.tools.web.context.return_value = "sonuçlar"
            with mock.patch.object(L, "data_path", lambda *p: Path(d).joinpath(*p)), \
                    mock.patch.object(K, "_view", kbase):
                loop = L.LearningLoop(brain)
                loop._known = lambda limit=40: ["Kullanıcı ESP32 ile kask yapıyor."]
                st = {}
                written = loop.research_topics(st, [(1, "user", "OLED gözler yapıyorum")])
                self.assertEqual(len(written), 1)
                self.assertTrue(any((Path(d) / "kb" / "ogrenilenler").glob("*.md")))
                self.assertEqual(loop.research_topics(st, []), [])        # bugün zaten yapıldı


@needs("numpy")
class InfoPanelTests(unittest.TestCase):
    def test_queries(self):
        from interface.info_hud import is_system_query, is_weather_query
        self.assertTrue(is_weather_query("yarın yağmur yağacak mı"))
        self.assertTrue(is_weather_query("hava nasıl"))
        self.assertFalse(is_weather_query("havalı bir şarkı aç"))
        self.assertTrue(is_system_query("sistem durumu nedir"))
        self.assertFalse(is_system_query("kaskın durumu nedir"))

    def test_sentences(self):
        from interface.info_hud import system_sentence, weather_sentence
        wx = {"current": {"temp": 10.2, "kind": "partly"},
              "daily": [{"kind": "cloud", "max": 13, "min": 4}, {"kind": "rain", "max": 16, "min": 10}]}
        s = weather_sentence(wx, "İstanbul")
        self.assertIn("10 derece", s)
        self.assertIn("Şemsiyenizi", s)
        self.assertIsNone(weather_sentence(None, "x"))
        self.assertIn("zorlanıyoruz", system_sentence({"cpu": 95, "ram": 40}))
        self.assertIn("yolunda", system_sentence({"cpu": 20, "ram": 40, "temp": 50}))


if __name__ == "__main__":
    unittest.main()
