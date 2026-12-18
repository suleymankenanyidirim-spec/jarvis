"""v3.5: saat, zamanlayıcı, hesap, dosya ve cihaz araçları. Ağ, Ollama ve gerçek kullanıcı klasörleri kullanılmaz."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests.test_brain import BrainTestBase, FakeResponse      # sahte requests kurar
from core import calculator, clock, devices, files, reminders, tool_registry
from core import brain as brain_mod
from core.background import BackgroundTaskManager
from core.tools import ToolManager


class ClockTest(unittest.TestCase):
    NOW = datetime(2026, 12, 18, 9, 5)

    def test_now_is_istanbul(self):
        self.assertEqual(clock.now().utcoffset().total_seconds(), 3 * 3600)
        self.assertIn("18 Aralık 2026 Cuma, 09:05", clock.describe(None, self.NOW))

    def test_days_left(self):
        for until, part in (("yılbaşı", "14 gün kaldı"), ("31 Aralık'a", "13 gün kaldı"), ("2026-12-18", "bugün"),
                            ("29 Ekim", "29 Ekim 2027 Cuma gününe 315"), ("01.12.2026", "17 gün önceydi"),
                            ("29 Şubat", "2028")):
            self.assertIn(part, clock.describe(until, self.NOW), until)
        for bad in ("bayram", "31 Şubat", "2026-13-40"):
            self.assertRaises(ValueError, clock.describe, bad, self.NOW)
            self.assertIsInstance(tool_registry.execute("get_time", {"until": bad}), str)


class CalculatorTest(unittest.TestCase):
    def test_expressions(self):
        for text, value in (("1.250,50 * 3", 3751.5), ("200'ün %15'i", 30), ("200 %15", 30), ("150 + %20", 180),
                            ("150 - %20", 120), ("100 + 20%", 120), ("17 % 5", 2), ("17%5", 2), ("%18 * 50", 9),
                            ("(100+50) + %20", 180), ("1000'in yüzde 8'i", 80), ("2^10", 1024), ("12 x 12", 144),
                            ("karekök(16)", 4), ("0.125*8", 1), ("2,5+2,5", 5), ("sin(30)", .5), ("max(3; 5)", 5)):
            self.assertAlmostEqual(calculator.evaluate(text), value, msg=text)

    def test_units(self):
        for args, out in ((("5 km kaç m",), "5 km = 5.000 m"), (("100 c", "f"), "100 c = 212 f"),
                          (("250 gr", "kg"), "250 gr = 0,25 kg"), (("3 saat kaç dakika?",), "3 saat = 180 dakika")):
            self.assertEqual(calculator.calculate(*args), out)
        self.assertRaises(calculator.CalcError, calculator.calculate, "5 km", "kg")
        self.assertRaises(calculator.CalcError, calculator.calculate, "5 km", "parsek")

    def test_direct_questions(self):
        for text, part in (("347 kere 29 kaç eder?", "= 10.063"), ("1250 liranın yüzde 18'i kaç", "= 225"),
                           ("Jarvis 12,5 artı 7,5 kaç", "= 20"), ("5 km kaç metre", "5 km = 5.000 metre"),
                           ("100 bölü 8 hesapla", "= 12,5")):
            self.assertIn(part, calculator.direct(text) or "", text)
        for text in ("1 dolar kaç lira", "100 lira kaç dolar", "saat kaç", "29 Ekim'e kaç gün var", "2 artı 2",
                     "İstanbul Ankara kaç km", "5 elmam var 2 tanesini yedim kaç kaldı", "1984 kaç sayfa",
                     "12.12.2026 ayın kaçı", "100 bölü 0 kaç eder"):
            self.assertIsNone(calculator.direct(text), text)

    def test_dangerous_input_is_rejected(self):
        for text in ("__import__('os').system('x')", "(1).__class__", "open('a')", "9**9**9", "10**100000", "[1]*9",
                     "'a'*9", "lambda: 1", "x:=1", "1/0", "(-8)**0.5", "1" * 300, "(" * 150, "", "True"):
            self.assertRaises(calculator.CalcError, calculator.evaluate, text)


class TimerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.t = datetime(2026, 12, 18, 9, 0).timestamp()
        self.said = []
        self.tasks = BackgroundTaskManager(state_path=str(self.dir / "gorev.json"))
        self.addCleanup(self.tasks.shutdown)
        self.svc = self.service()

    def service(self):
        return reminders.ReminderService(
            path=self.dir / "r.json", publish=lambda k, v: self.said.append(v), now=lambda: self.t,
            notify=lambda title, text: self.tasks.add_finished(title, text, "hatirlatma"))

    def test_timer_speaks_and_reaches_phone(self):
        with mock.patch.object(reminders, "service", return_value=self.svc):
            out = tool_registry.execute("set_timer", {"minutes": 1, "seconds": 30, "label": "makarna"})
            self.assertIn("1 dakika 30 saniye zamanlayıcı kuruldu", out)
            self.assertIn("makarna", tool_registry.execute("manage_reminders", {"action": "list"}))
        self.t += 91
        self.svc.tick()
        self.assertEqual(self.said, ["Efendim, 1 dakika 30 saniye doldu: makarna."])
        task = self.tasks.list()[0]
        self.assertEqual((task["status"], task["title"], task["kind"]), ("completed", "Zamanlayıcı: makarna", "hatirlatma"))
        self.assertEqual(task["result"], self.said[0])

    def test_restored_after_restart(self):
        self.svc.add("", minutes=10, kind="timer")
        again = self.service()
        self.assertEqual(len(again.list()), 1)
        self.t += 1800
        self.assertIn("kapalıyken bir zamanlayıcı bitti", again.tick()[0])
        self.assertEqual(len(self.tasks.list()), 1)

    def test_phone_failure_does_not_stop_speech(self):
        self.svc.notify = mock.Mock(side_effect=OSError())
        self.svc.add("çay", minutes=1)
        self.t += 61
        self.assertEqual(self.svc.tick(), ["Efendim, hatırlatma: çay"])

    def test_times(self):
        def at(text):
            return datetime.fromtimestamp(reminders.parse_at(text, self.t))
        self.assertEqual(at("yarın 9"), datetime(2026, 12, 19, 9, 0))
        self.assertEqual(at("Yarın saat 18:30"), datetime(2026, 12, 19, 18, 30))
        self.assertEqual(at("bugün 20.15"), datetime(2026, 12, 18, 20, 15))
        self.assertRaises(ValueError, self.svc.add, "x", at="2026-12-10 09:00")
        self.assertRaises(ValueError, self.svc.add, "x", at="bugün 25")

    def test_bad_timer(self):
        with mock.patch.object(reminders, "service", return_value=self.svc):
            for args in ({}, {"minutes": -5}, {"minutes": "çok"}):
                self.assertIn("Süreyi anlayamadım", tool_registry.execute("set_timer", args))
        self.assertEqual(self.svc.list(), [])


class FilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.root, self.outside = base / "Belgeler", base / "Gizli"
        for d in (self.root / "okul", self.outside):
            d.mkdir(parents=True)
        self.write(self.root / "okul" / "Fizik Raporu 2026.txt", "Sarkaç deneyi sonuçları.")
        self.write(self.root / "notlar.md", "a" * 50 + "SON")
        self.write(self.root / "config_local.py", 'PASSWORD = "gizli"')
        self.write(self.outside / "Fizik gizli.txt", "dışarıda")
        p = mock.patch.object(files, "roots", return_value=[self.root])
        p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def write(path, text):
        path.write_text(text, encoding="utf-8")

    def test_find(self):
        self.assertEqual([p.name for p in files.find("fizik rapor")], ["Fizik Raporu 2026.txt"])
        self.assertEqual([p.name for p in files.find("FİZİK")], ["Fizik Raporu 2026.txt"])
        self.assertEqual(files.find("config_local"), [])
        self.assertEqual(files.find(""), [])
        self.assertIn("bulamadım", tool_registry.execute("find_file", {"name": "yok böyle"}))

    def test_outside_is_refused(self):
        for path in (self.outside / "Fizik gizli.txt", self.root / ".." / "Gizli" / "Fizik gizli.txt"):
            self.assertEqual(files.read(str(path)), files.NOT_ALLOWED)
        self.assertIn("okumuyorum", files.read(str(self.root / "config_local.py")))

    def test_read_by_name_and_in_parts(self):
        self.assertIn("Sarkaç deneyi", files.read("fizik raporu 2026"))
        with mock.patch.object(files, "_cfg", side_effect=lambda n, d: 50 if n == "READ_FILE_MAX_CHARS" else d):
            first = files.read("notlar.md")
            self.assertIn("start=50", first)
            self.assertNotIn("SON", first)
            self.assertIn("SON", files.read("notlar.md", 50))

    def test_ambiguous_and_unreadable(self):
        self.write(self.root / "Fizik ödevi.txt", "x")
        self.assertIn("hangisi?", files.read("fizik"))
        (self.root / "foto.jpg").write_bytes(b"x")
        self.assertIn("okuyamam", files.read("foto.jpg"))
        (self.root / "bozuk.pdf").write_bytes(b"pdf degil")
        self.assertIn("ok", files.read("bozuk.pdf").lower())        # istisna değil, açıklama

    def test_open_file_uses_same_rules(self):
        tools = ToolManager.__new__(ToolManager)
        with mock.patch("core.tools.os.startfile", create=True) as start:
            self.assertIn("açıldı", tools.execute("open_file", {"path": "Fizik Raporu 2026.txt"}))
            start.assert_called_once_with(str(self.root / "okul" / "Fizik Raporu 2026.txt"))
            self.assertEqual(tools.execute("open_file", {"path": str(self.outside / "Fizik gizli.txt")}), files.NOT_ALLOWED)
            start.assert_called_once()


class DeviceBase:
    ITEMS = [{"ad": "masa lambası", "ip": "192.168.1.50", "komutlar": ["ac", "kapat"]},
             {"ad": "fan", "ip": "8.8.8.8", "komutlar": ["ac"]}]

    def set_devices(self, items=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "cihazlar.json"
        self.file.write_text(json.dumps(self.ITEMS if items is None else items, ensure_ascii=False), encoding="utf-8")
        self.http = mock.Mock(return_value=mock.Mock(status_code=200, text="ACILDI\n"))
        for p in (mock.patch.object(devices, "data_path", lambda *a: self.file),
                  mock.patch.object(devices, "_cfg", side_effect=lambda n, d: d),
                  mock.patch.object(devices.requests, "get", self.http, create=True)):
            p.start()
            self.addCleanup(p.stop)


class DeviceTest(DeviceBase, unittest.TestCase):
    def control(self, device, command):
        return tool_registry.execute("device_control", {"device": device, "command": command})

    def test_listed_command_is_sent(self):
        self.set_devices()
        self.assertEqual(self.control("Masa Lambası", "aç"), "masa lambası: ACILDI")
        self.assertEqual(self.http.call_args.args[0], "http://192.168.1.50/cmd")
        self.assertEqual(self.http.call_args.kwargs["params"], {"c": "ac"})
        self.assertFalse(self.http.call_args.kwargs["allow_redirects"])

    def test_unlisted_command_device_or_address_is_not_sent(self):
        self.set_devices()
        for device, command, part in (("masa lambası", "sil", "izinli değil"), ("masa lambası", "ac&c=sil", "izinli değil"),
                                      ("kapı", "ac", "adında bir cihaz yok"), ("fan", "ac", "yerel IP")):
            self.assertIn(part, self.control(device, command))
        self.http.assert_not_called()

    def test_status_and_errors(self):
        self.set_devices()
        self.http.side_effect = OSError("zaman aşımı")
        out = tool_registry.execute("device_status", {})
        self.assertIn("ulaşılamadı", out)
        self.assertIn("komutlar: ac, kapat", out)
        self.file.write_text("{bozuk", encoding="utf-8")
        self.assertIn("okunamadı", tool_registry.execute("device_status", {}))
        self.file.unlink()
        self.assertIn("Tanımlı cihaz yok", tool_registry.execute("device_status", {}))

    def test_helmet_is_listed_when_configured(self):
        self.set_devices([])
        with mock.patch.object(devices, "_cfg", side_effect=lambda n, d: "192.168.1.9" if n == "HELMET_WIFI_IP" else d), \
                mock.patch("core.helmet.HelmetController") as helmet:
            helmet.return_value.ac.return_value = "WiFi: ACILDI"
            self.assertEqual(self.control("kask", "ac"), "kask: WiFi: ACILDI")
            self.assertIn("izinli değil", self.control("kask", "patlat"))

    def test_direct_sentences(self):
        self.set_devices()
        on = ("device_control", {"device": "masa lambası", "command": "ac"})
        for text, result in (("Masa lambasını aç", on), ("masa lambası açık mı?", ("device_status", {"device": "masa lambası"})),
                             ("masa lambasını açma", None), ("lambayı aç", None), ("chrome'u aç", None)):
            self.assertEqual(devices.direct(text), result, text)


class BrainToolsTest(DeviceBase, BrainTestBase):
    def test_device_from_pc_and_phone(self):
        self.set_devices()
        self.brain.tools.execute.return_value = "masa lambası: ACILDI"
        self.assertEqual(self.brain.ask("masa lambasını aç"), "masa lambası: ACILDI")
        self.brain.tools.execute.assert_called_once_with("device_control", {"device": "masa lambası", "command": "ac"})
        self.brain.tools.execute.reset_mock()
        self.assertIn("telefondan kapalı", self.brain.ask("masa lambasını aç", session_id="phone-a", source="phone"))
        self.brain.tools.execute.assert_not_called()
        with mock.patch.object(brain_mod, "phone_allowed_tools", return_value=frozenset({"device_control"})):
            self.brain.ask("masa lambasını aç", session_id="phone-a", source="phone")
        self.brain.tools.execute.assert_called_once()

    def test_file_request_is_not_a_background_plan(self):
        self.brain.start_planned_task = mock.Mock()
        with self.patch_post([FakeResponse({"content": "özet"})]):
            self.assertEqual(self.brain.ask("fizik raporunu bul ve özetle"), "özet")
        self.brain.start_planned_task.assert_not_called()

    def test_time_is_in_every_request(self):
        with self.patch_post([FakeResponse({"content": "selam"})]):
            self.brain.ask("selam")
        self.assertIn("ŞU AN: ", json.dumps(self.posts[0]["payload"]["messages"], ensure_ascii=False))


class KeywordTest(unittest.TestCase):
    def test_tools_are_selected(self):
        for text, name in (("saat kaç", "get_time"), ("yılbaşına kaç gün kaldı", "get_time"),
                           ("10 dakikalık zamanlayıcı kur", "set_timer"), ("128 kere 46 kaç eder", "calculate"),
                           ("5 km kaç metre", "calculate"), ("yüzde 18 KDV ekle 500'e", "calculate"),
                           ("fizik raporunu bul", "find_file"), ("tez.pdf dosyasını özetle", "read_file"),
                           ("dosyayı bul ve aç", "open_file"), ("cihazların durumu ne", "device_status")):
            self.assertIn(name, brain_mod.select_tools(text) or (), text)

    def test_other_questions_are_not_captured(self):
        for text in ("python ile dosya okuyan kod yaz", "ESP32 ile Arduino'yu karşılaştır", "bana fıkra anlat"):
            self.assertFalse(tool_registry.specific_intent(text), text)


if __name__ == "__main__":
    unittest.main()
