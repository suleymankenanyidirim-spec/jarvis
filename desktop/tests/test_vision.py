"""v2.8 kamera/jest/duygu/sağlayıcı/öğrenme testleri (kamera gerekmez)."""
import json
import unittest
from unittest import mock

from tests.needs import needs

from vision import emotion as E
from vision import gestures as G
from vision.desktop_control import DesktopController

WRIST = (0.5, 0.8)
MCP = {"index": (0.45, 0.6), "middle": (0.5, 0.6), "ring": (0.55, 0.6), "pinky": (0.6, 0.62)}


def _finger(mcp, up):
    x, y = mcp
    if up:
        return [mcp, (x, y - 0.10), (x, y - 0.15), (x, y - 0.20)]
    return [mcp, (x, y + 0.05), (x, y + 0.08), (x, y + 0.05)]


def make_hand(thumb=False, index=False, middle=False, ring=False, pinky=False, dx=0.0, **tips):
    thumb_tip = (0.28, 0.6) if thumb else (0.47, 0.65)
    pts = [WRIST, (0.42, 0.75), (0.36, 0.7), (0.32, 0.65), thumb_tip]
    for name, up in (("index", index), ("middle", middle), ("ring", ring), ("pinky", pinky)):
        pts += _finger(MCP[name], up)
    for idx, p in tips.items():
        pts[int(idx[1:])] = p
    return [(x + dx, y) for x, y in pts]


class GestureTests(unittest.TestCase):
    def test_single_hand(self):
        self.assertEqual(G.classify_hand(make_hand()), "yumruk")
        self.assertEqual(G.classify_hand(make_hand(True, True, True, True, True)), "acik_el")
        self.assertEqual(G.classify_hand(make_hand(index=True)), "isaret")
        self.assertEqual(G.classify_hand(make_hand(index=True, middle=True)), "zafer")

    def test_wolf_and_rock(self):
        wolf = make_hand(index=True, pinky=True, p4=(0.5, 0.66))
        self.assertEqual(G.classify_hand(wolf), "kurt")
        self.assertEqual(G.classify_hand(make_hand(thumb=True, index=True, pinky=True)), "rock")

    def test_thumbs_up_and_ok(self):
        self.assertEqual(G.classify_hand(make_hand(p4=(0.36, 0.42))), "bas_parmak")
        ok = make_hand(middle=True, ring=True, pinky=True, p8=(0.40, 0.55), p4=(0.41, 0.555))
        self.assertEqual(G.classify_hand(ok), "tamam")

    def test_heart_two_hands(self):
        a = make_hand(p8=(0.60, 0.40), p4=(0.60, 0.60))
        b = make_hand(dx=0.1, p8=(0.52, 0.40), p4=(0.52, 0.60))
        self.assertEqual(G.classify([a, b])[0], "kalp")

    def test_square_two_hands(self):
        a = make_hand(thumb=True, index=True)
        b = make_hand(thumb=True, index=True, dx=0.5)
        self.assertEqual(G.classify([a, b])[0], "kare")
        self.assertEqual(G.classify([a])[0], "isaret")

    def test_stabilizer_needs_hold_and_cooldown(self):
        s = G.Stabilizer(hold=3, cooldown=5)
        self.assertIsNone(s.update("kalp", 0))
        self.assertIsNone(s.update("kalp", 0.1))
        self.assertEqual(s.update("kalp", 0.2), "kalp")
        self.assertIsNone(s.update("kalp", 0.3))           # aynı jest tekrar etmez
        for t in (1, 1.1, 1.2):
            s.update(None, t)
        for t in (2, 2.1, 2.2):
            out = s.update("kalp", t)
        self.assertIsNone(out)                             # bekleme süresi dolmadı


class EmotionTests(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(E.classify({})[0], "notr")
        self.assertEqual(E.classify({"mouthSmileLeft": 0.5, "mouthSmileRight": 0.5})[0], "mutlu")
        laugh = {"mouthSmileLeft": 0.9, "mouthSmileRight": 0.9, "jawOpen": 0.5}
        self.assertEqual(E.classify(laugh)[0], "gulme")
        sad = {"mouthFrownLeft": 0.5, "mouthFrownRight": 0.5, "browInnerUp": 0.5}
        self.assertEqual(E.classify(sad)[0], "uzgun")
        cry = dict(sad, eyeSquintLeft=0.6, eyeSquintRight=0.6, browInnerUp=0.7)
        self.assertEqual(E.classify(cry)[0], "aglama")
        surprise = {"jawOpen": 0.7, "eyeWideLeft": 0.5, "eyeWideRight": 0.5, "browInnerUp": 0.4}
        self.assertEqual(E.classify(surprise)[0], "saskin")
        angry = {"browDownLeft": 0.7, "browDownRight": 0.7, "mouthPressLeft": 0.4, "mouthPressRight": 0.4}
        self.assertEqual(E.classify(angry)[0], "kizgin")

    def test_smoother_reports_change_once(self):
        sm = E.EmotionSmoother(alpha=1.0, hold=3)
        happy = {"mouthSmileLeft": 0.6, "mouthSmileRight": 0.6}
        outs = [sm.update(happy) for _ in range(6)]
        self.assertEqual([o for o in outs if o], ["mutlu"])


class FakeBackend:
    def __init__(self):
        self.calls = []

    def size(self):
        return (1920, 1080)

    def move(self, x, y):
        self.calls.append(("move", round(x), round(y)))

    def down(self):
        self.calls.append(("down",))

    def up(self):
        self.calls.append(("up",))

    def click(self):
        self.calls.append(("click",))

    def scroll(self, a):
        self.calls.append(("scroll", a))

    def hotkey(self, *k):
        self.calls.append(("hotkey",) + k)


class DesktopControlTests(unittest.TestCase):
    def setUp(self):
        self.be = FakeBackend()
        self.dc = DesktopController(self.be)
        self.dc.toggle(now=100)

    def test_pointer_and_click(self):
        hand = make_hand(index=True)
        self.dc.update(hand, "isaret", now=101)
        self.assertEqual(self.be.calls[0][0], "move")
        pinch = make_hand(index=True, p4=(0.45, 0.42))
        self.dc.update(pinch, "isaret", now=101.1)
        self.dc.update(hand, "isaret", now=101.2)
        self.assertIn(("click",), self.be.calls)

    def test_drag(self):
        pinch = make_hand(index=True, p4=(0.45, 0.42))
        self.dc.update(pinch, None, now=101)
        self.dc.update(pinch, None, now=101.7)
        self.dc.update(make_hand(index=True), "isaret", now=101.8)
        kinds = [c[0] for c in self.be.calls]
        self.assertIn("down", kinds)
        self.assertIn("up", kinds)
        self.assertNotIn("click", kinds)

    def test_fist_exits(self):
        self.dc.update(make_hand(), "yumruk", now=101)
        self.assertEqual(self.dc.update(make_hand(), "yumruk", now=102.1), "çıkış")
        self.assertFalse(self.dc.active)

    def test_swipe_alt_tab(self):
        for i, t in enumerate((101, 101.1, 101.2)):
            self.dc.update(make_hand(True, True, True, True, True, dx=i * 0.3), "acik_el", now=t)
        self.assertIn(("hotkey", "alt", "tab"), self.be.calls)

    def test_inactive_does_nothing(self):
        self.dc.toggle(now=200)
        self.dc.update(make_hand(index=True), "isaret", now=201)
        self.assertEqual(self.be.calls, [])


class ProviderTests(unittest.TestCase):
    def setUp(self):
        from core import providers
        self.P = providers

    def test_ids_and_anthropic_conversion(self):
        msgs = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "kaskın durumu?"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "helmet_control", "arguments": {"action": "durum"}}}]},
            {"role": "tool", "tool_name": "helmet_control", "content": "WiFi: açık"},
        ]
        self.P._ensure_ids(msgs)
        cid = msgs[2]["tool_calls"][0]["id"]
        self.assertEqual(msgs[3]["tool_call_id"], cid)
        tools = [{"type": "function", "function": {"name": "helmet_control", "description": "d",
                                                    "parameters": {"type": "object"}}}]
        system, out, atools = self.P._to_anthropic(msgs, tools)
        self.assertEqual(system, "sys")
        self.assertEqual([m["role"] for m in out], ["user", "assistant", "user"])
        self.assertEqual(out[1]["content"][0]["type"], "tool_use")
        self.assertEqual(out[2]["content"][0]["tool_use_id"], cid)
        self.assertEqual(atools[0]["input_schema"], {"type": "object"})

    def test_openai_roundtrip(self):
        msg = {"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function",
             "function": {"name": "open_application", "arguments": '{"app": "chrome"}'}}]}
        out = self.P._from_openai_message(msg)
        self.assertEqual(out["tool_calls"][0]["function"]["arguments"], {"app": "chrome"})
        back = self.P._to_openai_messages([out, {"role": "tool", "tool_call_id": "c1", "content": "ok"}])
        self.assertEqual(json.loads(back[0]["tool_calls"][0]["function"]["arguments"]), {"app": "chrome"})

    def test_chat_anthropic_parses_tool_use(self):
        # v3.4: ham HTTP yerine resmi SDK (core/claude.py)
        from types import SimpleNamespace as NS
        from core import claude
        resp = NS(model="claude-haiku-5-5", stop_reason="tool_use", usage=NS(), content=[
            NS(type="text", text="Bakıyorum."),
            NS(type="tool_use", id="tu1", name="helmet_control", input={"action": "durum"})])
        with mock.patch.dict("sys.modules", {"anthropic": NS(AnthropicError=RuntimeError)}), \
                mock.patch.object(claude, "unavailable", return_value=""), \
                mock.patch.object(claude.spending, "record"), \
                mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-ant-test"}), \
                mock.patch.object(claude, "_get_client") as client:
            client.return_value.messages.create.return_value = resp
            out = self.P.chat("anthropic", [{"role": "user", "content": "selam"}], [])
        self.assertEqual(out["tool_calls"][0]["id"], "tu1")
        self.assertEqual(out["tool_calls"][0]["function"]["name"], "helmet_control")

    def test_no_key_raises(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(RuntimeError):
                self.P.chat("openai", [{"role": "user", "content": "x"}])


class LearnerAndEventsTests(unittest.TestCase):
    def test_parse_facts_filters_sensitive(self):
        from core.learner import LearningLoop
        txt = 'Tamam: ["Kullanıcı ESP32 ile kask yapıyor.", "Kullanıcının şifresi 1234.", "x"]'
        self.assertEqual(LearningLoop.parse_facts(txt), ["Kullanıcı ESP32 ile kask yapıyor."])
        self.assertEqual(LearningLoop.parse_facts("yok"), [])

    def test_run_once_saves_memories(self):
        import tempfile
        from pathlib import Path
        from core import learner as L
        from core.memory import MemoryStore
        with tempfile.TemporaryDirectory() as d:
            mem = MemoryStore(Path(d) / "m.db")
            for i in range(6):
                mem.save_message("user", f"mesaj {i}: Godot ile oyun yapıyorum")
            brain = mock.Mock()
            brain.memory = mem
            brain._local_chat_text.return_value = '["Kullanıcı Godot ile oyun geliştiriyor."]'
            brain.plain_chat.return_value = '["Kullanıcı Godot ile oyun geliştiriyor."]'
            brain.tools = None
            from core import knowledge as K
            with mock.patch.object(L, "data_path", lambda *p: Path(d).joinpath(*p)),                     mock.patch.object(K, "_view", K._LearnerView(K.KnowledgeBase(Path(d) / "kb", index_path=Path(d) / "idx.db"))):   # gerçek depoya yazma
                loop = L.LearningLoop(brain)
                self.assertIn("1 yeni bilgi", loop.run_once())
                self.assertEqual(loop.run_once(), "Yeni bilgi yok.")      # aynı mesajlar tekrar işlenmez
                log = (Path(d) / "ogrenme_gunlugu.md").read_text("utf-8")
                self.assertIn("öğrenildi: Kullanıcı Godot", log)
                self.assertIn("Yeterli yeni konuşma yok", log)
            self.assertIn("Kullanıcı Godot ile oyun geliştiriyor.", mem.relevant_memories("Godot"))

    def test_events_and_camera_context(self):
        import time
        from core import events
        events.drain()
        events.publish("HOLOGRAM", "x")
        self.assertEqual(events.drain(), [("HOLOGRAM", "x")])
        events.set_state(camera_on=True, emotion="mutlu", emotion_at=time.time())
        self.assertIn("mutlu", events.camera_context())
        events.set_state(camera_on=False)
        self.assertEqual(events.camera_context(), "")

    @needs("numpy")
    def test_helmet_status_query(self):
        from interface.camera_hud import is_helmet_status_query
        self.assertTrue(is_helmet_status_query("Kaskın durumu nedir"))
        self.assertTrue(is_helmet_status_query("zırh nasıl"))
        self.assertFalse(is_helmet_status_query("hava durumu nedir"))

    def test_helmet_tool_publishes_hologram(self):
        from core import events
        from core.tools import ToolManager
        tm = ToolManager.__new__(ToolManager)
        tm.helmet = mock.Mock()
        tm.helmet.durum.return_value = "WiFi: vizör açık"
        events.drain()
        out = tm.execute("helmet_control", {"action": "durum"})
        self.assertIn("vizör açık", out)
        self.assertEqual(events.drain(), [("HOLOGRAM", "WiFi: vizör açık")])


class V281Tests(unittest.TestCase):
    def test_resting_face_is_neutral(self):
        rest = {"mouthFrownLeft": 0.12, "mouthFrownRight": 0.1, "browInnerUp": 0.25,
                "mouthSmileLeft": 0.03, "mouthSmileRight": 0.03}
        self.assertEqual(E.classify(rest)[0], "notr")

    def test_greeting_by_time(self):
        import random
        from datetime import datetime
        from core.greetings import greeting, part_of_day
        self.assertEqual(part_of_day(8), "sabah")
        self.assertEqual(part_of_day(15), "oglen")
        self.assertEqual(part_of_day(20), "aksam")
        self.assertEqual(part_of_day(2), "gece")
        g = greeting(datetime(2026, 11, 25, 8, 0), random.Random(1))
        self.assertTrue(g.startswith("Günaydın efendim"))
        g = greeting(datetime(2026, 11, 25, 20, 0), random.Random(1), extra=["X"])
        self.assertIn("efendim", g)

    @needs("numpy")
    def test_camera_voice_commands(self):
        import time as _t
        from interface.camera_hud import CameraHUDMixin

        class Fake(CameraHUDMixin):
            def __init__(self):
                self.cam_open, self.cam_anim_t, self.camera = False, 0.0, None
                self.started = self.said = 0
                self.speaker = mock.Mock()

            def start_camera(self):
                self.started += 1

            def stop_camera(self):
                self.camera = None

            def show_subtitle(self, text, speak_sync=True):
                self.said += 1

        h = Fake()
        self.assertTrue(h.handle_camera_command("Kamerayı aç"))
        self.assertTrue(h.cam_open)
        self.assertEqual(h.started, 1)
        self.assertFalse(h.handle_camera_command("hava nasıl"))
        self.assertTrue(h.cam_open)                          # başka söz kapatmaz
        self.assertGreater(h.camera_panel_progress(_t.time() + 5), 0.99)
        self.assertTrue(h.handle_camera_command("kamerayı kapat"))
        self.assertFalse(h.cam_open)
        self.assertEqual(h.camera_panel_progress(_t.time() + 5), 0.0)


if __name__ == "__main__":
    unittest.main()
