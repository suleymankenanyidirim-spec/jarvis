"""v2.9/v3.2: araç kaydı, konuya göre araç seçimi, bulut beyin, uygulama keşfi, hatırlatıcı, medya, beyin."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from tests.needs import needs


def _names(tools):
    return [t["function"]["name"] for t in tools]


class RegistryTests(unittest.TestCase):
    def test_new_tools_are_in_TOOLS(self):
        from core.tools import TOOLS
        names = _names(TOOLS)
        for n in ("get_weather", "set_reminder", "manage_reminders", "media_control", "set_brain",
                  "camera_control", "computer_task", "knowledge_search"):
            self.assertIn(n, names)
        self.assertEqual(len(names), len(set(names)), "aynı araç iki kez tanımlı")

    def test_toolmanager_runs_registry_tool(self):
        from core.tools import ToolManager
        tm = ToolManager(memory=None)
        with mock.patch("core.media.control", return_value="Ses %30 yapıldı.") as ctl:
            out = tm.execute("media_control", {"action": "set_volume", "level": 30})
        self.assertEqual(out, "Ses %30 yapıldı.")
        ctl.assert_called_once_with("set_volume", 30, None)

    def test_select_keeps_core_and_topic_tools_only(self):
        from core import brain as B
        pick = lambda text: _names(B.filter_tools(B.select_tools(text)))
        weather = pick("Ankara'da yarın yağmur var mı")
        self.assertIn("get_weather", weather)
        self.assertIn("web_search", weather)                  # çekirdek
        self.assertNotIn("mouse_click", weather)
        self.assertNotIn("helmet_control", weather)
        self.assertLess(len(weather), len(B.TOOLS) // 2)
        self.assertIn("helmet_control", pick("Kaskı aç"))
        self.assertIn("set_reminder", pick("10 dakika sonra çayı hatırlat"))
        self.assertIn("media_control", pick("sesi biraz kıs"))
        self.assertIn("set_brain", pick("Claude ile cevap ver"))
        self.assertIn("camera_control", pick("geniş kamerayı aç"))
        from core import tool_registry as R
        self.assertEqual(R.matching("merhaba nasılsın"), [])   # re.I yok: "nasılsın" içindeki "sıl" "sil" sayılmaz
        self.assertIsNone(B.select_tools("merhaba nasılsın"))   # konu yok -> hepsi

    def test_specific_intent(self):
        from core import tool_registry as R
        self.assertTrue(R.specific_intent("10 dakika sonra hatırlat"))
        self.assertFalse(R.specific_intent("bugün dolar kaç lira"))


def _bare_brain():
    """Ağır kurulumu (hafıza dosyası, telefon, depo) atlayan beyin."""
    from core.brain import JarvisBrain
    b = JarvisBrain.__new__(JarvisBrain)
    b._init_ollama_lock()
    b.memory = mock.Mock(build_context=mock.Mock(return_value=([], [])))
    b.tools = mock.Mock()
    b.tools.web.should_search.return_value = True
    b.knowledge = None
    b.home = None
    b.weather_enabled = b.wiki_enabled = False
    b.direct_helmet = False
    return b


class _Resp:
    def __init__(self, message):
        self.message = message

    def raise_for_status(self):
        pass

    def json(self):
        return {"message": self.message}


class BrainMergeTests(unittest.TestCase):
    def test_local_model_gets_topic_tools_and_context(self):
        b = _brain = _bare_brain()
        seen = {}

        def post(url, json=None, **kw):
            seen.update(json)
            return _Resp({"role": "assistant", "content": "tamam"})
        with mock.patch("core.brain.requests.post", side_effect=post):
            self.assertEqual(b.ask("sesi yüzde 30 yap", allow_planning=False), "tamam")
        names = _names(seen["tools"])
        self.assertIn("media_control", names)
        self.assertNotIn("keyboard_press", names)
        b.tools.web.search.assert_not_called()                # medya aracı var, ön web araması yok
        ctx = seen["messages"][1]["content"]
        self.assertIn("ŞU AN:", ctx)
        self.assertIn("BEYİN", ctx)

    def _cloud(self, chat):
        return mock.patch.dict("os.environ", {"JARVIS_NO_CLOUD": ""}), \
            mock.patch("core.providers.brain_provider", return_value="anthropic"), \
            mock.patch("core.providers.has_key", return_value=True), \
            mock.patch("core.providers.chat", side_effect=chat)

    def test_cloud_brain_respects_tool_restriction(self):
        b = _bare_brain()
        calls = []
        env, prov, key, chat = self._cloud(lambda p, m, t: calls.append(t) or {"role": "assistant", "content": "ok"})
        with env, prov, key, chat, mock.patch("core.brain.requests.post") as post:
            self.assertEqual(b._chat([{"role": "user", "content": "x"}], frozenset({"web_search"}))["content"], "ok")
        post.assert_not_called()
        self.assertEqual(_names(calls[0]), ["web_search"])     # telefon kısıtı buluta da geçer

    def test_cloud_error_falls_back_to_ollama(self):
        b = _bare_brain()
        def boom(*a):
            raise RuntimeError("401")
        env, prov, key, chat = self._cloud(boom)
        with env, prov, key, chat, \
                mock.patch("core.brain.requests.post", return_value=_Resp({"role": "assistant", "content": "yerel"})):
            self.assertEqual(b._chat([{"role": "user", "content": "x"}])["content"], "yerel")

    def test_cloud_stream_and_tool_ids(self):
        b = _bare_brain()
        b.tools.execute.return_value = "Ses %30 yapıldı."
        seen = []

        def chat(p, messages, tools):
            seen.append([dict(m) for m in messages])
            if len(seen) == 1:
                return {"role": "assistant", "content": "",
                        "tool_calls": [{"id": "tu_1", "function": {"name": "media_control",
                                                                    "arguments": {"action": "set_volume", "level": 30}}}]}
            return {"role": "assistant", "content": "Ses ayarlandı."}
        env, prov, key, ch = self._cloud(chat)
        with env, prov, key, ch:
            events = list(b.ask_stream("sesi yüzde 30 yap", allow_planning=False))
        self.assertEqual(events[-1], {"type": "done", "reply": "Ses ayarlandı."})
        tool_msgs = [m for m in seen[1] if m.get("role") == "tool"]
        self.assertEqual(tool_msgs[0]["tool_call_id"], "tu_1")

    def test_ensure_ids_multi_round(self):
        from core import providers
        msgs = [{"role": "assistant", "tool_calls": [{"id": "a", "function": {"name": "x"}}]},
                {"role": "tool", "tool_call_id": "a", "content": "1"},
                {"role": "assistant", "tool_calls": [{"id": "b", "function": {"name": "y"}}]},
                {"role": "tool", "content": "2"}]
        providers._ensure_ids(msgs)
        self.assertEqual(msgs[3]["tool_call_id"], "b")       # eskiden yanlışlıkla "a" alıyordu

    def test_plain_chat_for_learner(self):
        b = _bare_brain()
        with mock.patch("core.brain.requests.post",
                        return_value=_Resp({"content": "<think>x</think>[\"bilgi\"]"})) as post:
            self.assertEqual(b.plain_chat("çıkar", schema={"type": "array"}), '["bilgi"]')
        self.assertEqual(post.call_args[1]["json"]["format"], {"type": "array"})


class AppTests(unittest.TestCase):
    ENTRIES = [
        {"name": "Bambu Studio", "appid": "{6D80}\\Bambu Studio\\bambu-studio.exe"},
        {"name": "Visual Studio Code", "appid": "Microsoft.VisualStudioCode"},
        {"name": "Visual Studio 2022", "appid": "VisualStudio.17"},
        {"name": "Google Chrome", "appid": "Chrome"},
        {"name": "Hesap Makinesi", "appid": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"},
        {"name": "Spotify", "path": "C:/x/Spotify.lnk"},
    ]

    def setUp(self):
        from core import apps
        self.apps = apps
        self.tmp = tempfile.TemporaryDirectory()
        self.scans = 0

        def scanner():
            self.scans += 1
            return list(self.ENTRIES)
        self.ix = apps.AppIndex(path=Path(self.tmp.name) / "ix.json", scanner=scanner)

    def tearDown(self):
        self.tmp.cleanup()

    def test_norm_strips_turkish_suffixes(self):
        self.assertEqual(self.apps.norm("Bambu Studio'yu"), "bambu studio")
        self.assertEqual(self.apps.norm("Hesap Makinesİ uygulamasını"), "hesap makinesi")

    def test_find(self):
        f = lambda q: (self.ix.find(q, retry=False) or {}).get("name")
        self.assertEqual(f("bambu studio'yu"), "Bambu Studio")
        self.assertEqual(f("bambu"), "Bambu Studio")
        self.assertEqual(f("vs code"), "Visual Studio Code")
        self.assertEqual(f("krom"), "Google Chrome")
        self.assertEqual(f("spotifay"), "Spotify")              # yazım hatası
        self.assertIsNone(f("photoshop"))
        self.assertIsNone(f("a"))

    def test_cache_and_refresh_on_miss(self):
        self.ix.find("bambu")
        self.assertEqual(self.scans, 1)
        self.ix.entries = None                                   # dosyadan okunmalı
        self.ix.find("bambu")
        self.assertEqual(self.scans, 1)
        self.ix.find("photoshop")                                # bulunamadı → bir kez yenile
        self.assertEqual(self.scans, 2)

    def test_launch_uses_shell_appsfolder(self):
        with mock.patch("subprocess.Popen") as popen:
            self.apps.launch(self.ENTRIES[0])
        self.assertEqual(popen.call_args[0][0][1], "shell:AppsFolder\\{6D80}\\Bambu Studio\\bambu-studio.exe")

    def test_open_app_fuzzy_launches_and_suggests(self):
        # Hiçbir testte gerçek uygulama açılmasın: launch hep taklit.
        with mock.patch.object(self.apps, "index", return_value=self.ix), \
                mock.patch.object(self.apps, "launch", return_value="açıldı") as launch:
            self.assertEqual(self.apps.open_app("bambo stüdyo"), "açıldı")    # sesten yazım hatası
            self.assertEqual(launch.call_args[0][0]["name"], "Bambu Studio")
            launch.reset_mock()
            out = self.apps.open_app("bambu yazıcı")
            launch.assert_not_called()
        self.assertIn("Şunlardan biri mi: Bambu Studio", out)

    @needs("psutil")
    def test_matching_processes_skips_protected_and_self(self):
        import os

        class P:
            def __init__(self, pid, name):
                self.info = {"pid": pid, "name": name}
        procs = [P(10, "bambu-studio.exe"), P(11, "explorer.exe"), P(os.getpid(), "bambu-studio.exe"),
                 P(12, "chrome.exe")]
        with mock.patch.object(self.apps, "index", return_value=self.ix):
            hits = self.apps.matching_processes("Bambu Studio", procs)
            self.assertEqual(hits, [(10, "bambu-studio.exe")])
            self.assertEqual(self.apps.matching_processes("explorer", procs), [])

    def test_toolmanager_open_falls_back_to_index(self):
        from core.tools import ToolManager
        tm = ToolManager(memory=None)
        with mock.patch("core.apps.open_app", return_value="Bambu Studio açıldı.") as op:
            self.assertEqual(tm.execute("open_application", {"app": "Bambu Studio"}), "Bambu Studio açıldı.")
        op.assert_called_once_with("Bambu Studio")


class WeatherTests(unittest.TestCase):
    FORECAST = {"current": {"temperature_2m": 7.4, "apparent_temperature": 4.1, "relative_humidity_2m": 80,
                            "wind_speed_10m": 12, "weather_code": 61},
                "daily": {"time": ["2026-12-13", "2026-12-14"], "weather_code": [61, 3],
                          "temperature_2m_max": [9, 10], "temperature_2m_min": [4, 5],
                          "precipitation_probability_max": [90, 20]}}

    def test_panel_fetch(self):
        from core import weather
        http = mock.Mock()
        http.get.return_value = mock.Mock(json=mock.Mock(return_value=self.FORECAST))
        wx = weather.fetch(41.0, 29.0, 2, http=http)
        self.assertEqual(wx["current"]["kind"], "rain")
        self.assertEqual(wx["daily"][1]["kind"], "cloud")

    @needs("numpy")
    def test_weather_questions_go_to_cards_not_panel(self):
        from interface.info_hud import InfoHUDMixin
        hud = InfoHUDMixin()
        hud.wx, hud.info_panel = None, None
        hud.speaker = mock.Mock()
        hud.show_subtitle = mock.Mock()
        self.assertFalse(hud.handle_info_command("Ankara'da hava nasıl"))   # beyin + hava kartı
        with mock.patch.object(InfoHUDMixin, "_refresh_and_say_weather", create=True):
            self.assertTrue(hud.handle_info_command("hava durumu", force=True))   # W tuşu
        import config
        with mock.patch.object(config, "VISUAL_CARDS", False, create=True), \
                mock.patch.object(InfoHUDMixin, "_refresh_and_say_weather", create=True):
            self.assertTrue(hud.handle_info_command("hava nasıl"))     # kartlar kapalıyken eski panel


class ReminderTests(unittest.TestCase):
    def setUp(self):
        from core import reminders
        self.R = reminders
        self.tmp = tempfile.TemporaryDirectory()
        self.t = datetime(2026, 12, 13, 16, 0).timestamp()
        self.said = []
        self.svc = reminders.ReminderService(path=Path(self.tmp.name) / "r.json",
                                             publish=lambda k, v: self.said.append((k, v)),
                                             now=lambda: self.t)

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_at(self):
        p = lambda s: datetime.fromtimestamp(self.R.parse_at(s, self.t))
        self.assertEqual(p("18:30"), datetime(2026, 12, 13, 18, 30))
        self.assertEqual(p("09:00"), datetime(2026, 12, 14, 9, 0))      # geçti → yarın
        self.assertEqual(p("2026-12-20 08:15"), datetime(2026, 12, 20, 8, 15))
        self.assertEqual(p("2026-12-20T08:15"), datetime(2026, 12, 20, 8, 15))
        with self.assertRaises(ValueError):
            self.R.parse_at("akşam", self.t)

    def test_fires_once_and_persists(self):
        self.svc.add("çay demlendi", minutes=10)
        self.assertEqual(self.svc.tick(), [])
        again = self.R.ReminderService(path=self.svc.path, publish=None, now=lambda: self.t)
        self.assertEqual(len(again.list()), 1)                    # dosyadan okundu
        self.t += 600
        self.assertEqual(self.svc.tick(), ["Efendim, hatırlatma: çay demlendi"])
        self.assertEqual(self.said, [("SAY", "Efendim, hatırlatma: çay demlendi")])
        self.assertEqual(self.svc.tick(), [])
        self.assertEqual(json.loads(self.svc.path.read_text(encoding="utf-8")), [])

    def test_missed_and_stale(self):
        self.svc.add("toplantı", at="16:30")
        self.svc.add("eski", minutes=1)
        self.t += 13 * 3600
        out = self.svc.tick()
        self.assertEqual(out, [])                                  # 12 saatten eski → sessiz
        self.svc.add("ilaç", minutes=1)
        self.t += 600
        self.assertIn("kaçırılan", self.svc.tick()[0])

    def test_cancel(self):
        a = self.svc.add("çay", minutes=5)
        self.svc.add("toplantı", minutes=50)
        self.assertEqual(self.svc.cancel(a["id"]), 1)
        self.assertEqual(self.svc.cancel("toplan"), 1)
        self.assertEqual(self.svc.cancel("yok"), 0)
        self.svc.add("x", minutes=1)
        self.assertEqual(self.svc.cancel("hepsi"), 1)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            self.svc.add("x")
        with self.assertRaises(ValueError):
            self.svc.add("x", minutes=0)

    def test_tool_text(self):
        from core import tools_v29
        with mock.patch.object(self.R, "service", return_value=self.svc):
            out = tools_v29.set_reminder({"message": "çay", "minutes": 5})
            self.assertIn("Hatırlatıcı kuruldu", out)
            self.assertIn("çay", tools_v29.manage_reminders({"action": "list"}))
            self.assertIn("1 hatırlatıcı iptal", tools_v29.manage_reminders({"action": "cancel", "target": "all"}))
            self.assertIn("Ne zaman", tools_v29.set_reminder({"message": "çay"}))

    def test_now_text(self):
        self.assertEqual(self.R.now_text(datetime(2026, 12, 13, 16, 52)), "13 Aralık 2026 Pazar, 16:52")


class MediaTests(unittest.TestCase):
    def test_set_volume(self):
        from core import media
        g = mock.Mock()
        self.assertEqual(media.control("set_volume", level=30, gui=g), "Ses %30 yapıldı.")
        g.press.assert_any_call("volumedown", presses=50)
        g.press.assert_any_call("volumeup", presses=15)

    def test_other_actions(self):
        from core import media
        g = mock.Mock()
        media.control("volume_down", amount=20, gui=g)
        g.press.assert_called_with("volumedown", presses=10)
        media.control("next", gui=g)
        g.press.assert_called_with("nexttrack")
        self.assertIn("Geçersiz", media.control("dans", gui=g))
        self.assertIn("Hangi seviye", media.control("set_volume", gui=g))


class BrainSwitchTests(unittest.TestCase):
    def test_set_brain(self):
        from core import providers, tools_v29
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(providers, "data_path", lambda *p: Path(d).joinpath(*p)), \
                mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "x"}, clear=False):
            out = tools_v29.set_brain({"provider": "anthropic"})
            self.assertIn("CLAUDE", out)
            self.assertEqual(providers.brain_provider(), "anthropic")
            self.assertIn("CLAUDE", tools_v29.brain_line())
            with mock.patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
                self.assertIn("anahtarı girilmemiş", tools_v29.set_brain({"provider": "openai"}))
            self.assertEqual(providers.brain_provider(), "anthropic")
            self.assertIn("YEREL", tools_v29.set_brain({"provider": "yerel"}))


if __name__ == "__main__":
    unittest.main()
