"""v2.8.2: tüm vücut, 3B nesne, bilgisayar kontrolü testleri (kamera/ekran gerekmez)."""
import unittest
from unittest import mock

try:
    from tests.test_vision import make_hand
except ImportError:                      # tests/ klasöründen tek başına çalıştırma
    from test_vision import make_hand
from tests.needs import missing

if missing("numpy"):
    raise unittest.SkipTest("numpy kurulu değil")

from vision import body as B
from vision.object3d import HoloObject, SHAPES, build_mesh


def make_body(lw=(0.30, 0.55), rw=(0.70, 0.55), nose=(0.5, 0.2), vis=0.9):
    p = [(0.5, 0.5, 0.0)] * 33
    p = list(p)
    def put(i, xy):
        p[i] = (xy[0], xy[1], vis)
    put(B.NOSE, nose)
    put(B.L_SH, (0.42, 0.35)); put(B.R_SH, (0.58, 0.35))
    put(B.L_EL, (0.38, 0.45)); put(B.R_EL, (0.62, 0.45))
    put(B.L_WR, lw); put(B.R_WR, rw)
    put(B.L_HIP, (0.45, 0.65)); put(B.R_HIP, (0.55, 0.65))
    put(B.L_KN, (0.45, 0.8)); put(B.R_KN, (0.55, 0.8))
    return p


class BodyTests(unittest.TestCase):
    def test_postures(self):
        self.assertEqual(B.classify_pose(make_body(lw=(0.40, 0.1), rw=(0.60, 0.1))), "kollar_yukari")
        self.assertEqual(B.classify_pose(make_body(lw=(0.20, 0.35), rw=(0.80, 0.35))), "t_poz")
        self.assertEqual(B.classify_pose(make_body(lw=(0.40, 0.1))), "tek_kol_yukari")
        self.assertEqual(B.classify_pose(make_body(lw=(0.45, 0.66), rw=(0.55, 0.66))), "eller_belde")
        self.assertEqual(B.classify_pose(make_body()), "ayakta")
        self.assertIsNone(B.classify_pose(make_body(vis=0.1)))


def pinch_hand(dx=0.0, dy=0.0):
    h = make_hand(index=True, p8=(0.45, 0.42), p4=(0.45, 0.43))
    return [(x + dx, y + dy) for x, y in h]


class ObjectTests(unittest.TestCase):
    def test_meshes_build(self):
        for s in SHAPES:
            v, (e, t) = build_mesh(s)
            self.assertGreater(len(v), 4)
            self.assertTrue(e.max() < len(v) and t.max() < len(v))

    def test_one_hand_pinch_moves(self):
        o = HoloObject()
        o.update([pinch_hand()], [None], 0.03, 0)
        o.update([pinch_hand(0.2, 0.1)], [None], 0.03, 0.03)
        self.assertAlmostEqual(o.x, 0.7, places=3)
        self.assertAlmostEqual(o.y, 0.6, places=3)
        self.assertTrue(o.grabbed)

    def test_two_hand_pinch_scales_and_stretches(self):
        o = HoloObject()
        o.update([pinch_hand(-0.1), pinch_hand(0.1)], [None, None], 0.03, 0)
        o.update([pinch_hand(-0.25), pinch_hand(0.25)], [None, None], 0.03, 0.03)
        self.assertGreater(o.scale, 1.5)
        self.assertGreater(o.sx, o.sy)                 # yatay açınca genişler

    def test_fist_resets_and_ok_cycles_shape(self):
        o = HoloObject()
        o.x = 0.9
        o.update([make_hand()], ["yumruk"], 0.03, 0)
        o.update([make_hand()], ["yumruk"], 0.03, 1.3)
        self.assertEqual(o.x, 0.5)
        o.next_shape()
        self.assertEqual(o.shape, "kure")

    def test_v_changes_roundness(self):
        o = HoloObject()
        e0 = o.exp
        v = make_hand(index=True, middle=True)
        o.update([v], ["zafer"], 0.03, 0)
        o.update([[(x, y - 0.2) for x, y in v]], ["zafer"], 0.03, 0.03)
        self.assertGreater(o.exp, e0)

    def test_projection_inside_rect(self):
        o = HoloObject()
        pts, depth, e, t, v = o.project((0, 0, 1280, 960))
        self.assertTrue((pts[:, 0] > 300).all() and (pts[:, 0] < 980).all())


class ComputerTests(unittest.TestCase):
    def test_parse_action(self):
        from core.computer import parse_action
        a = parse_action('Tamam:\n{"dusunce": "Başlat menüsü", "eylem": "CLICK", "x": 10, "y": 20}')
        self.assertEqual(a["eylem"], "click")
        with self.assertRaises(ValueError):
            parse_action("bilmiyorum")

    def test_run_step_scales_coordinates(self):
        from core import computer as C
        with mock.patch.object(C, "mouse", return_value="ok") as m:
            C.run_step({"eylem": "click", "x": 100, "y": 50}, 1.5)
        m.assert_called_with("click", 150, 75)

    def test_agent_stops_on_ask_and_done(self):
        from core import computer as C
        with mock.patch.object(C, "vision_backend", return_value=("ollama", "x")), \
                mock.patch.object(C, "screenshot", return_value=("b64", 1.5, (1280, 720))), \
                mock.patch.object(C, "run_step", return_value="ok") as rs, \
                mock.patch.object(C, "ask_vision", side_effect=[
                    '{"eylem": "click", "x": 1, "y": 2, "dusunce": "a"}',
                    '{"eylem": "ask", "metin": "Şifre gerekiyor"}']), \
                mock.patch.object(C.time, "sleep"):
            out = C.ComputerAgent().run("giriş yap")
        self.assertIn("Şifre gerekiyor", out)
        self.assertEqual(rs.call_count, 1)

    def test_agent_stops_repeating_same_step(self):
        from core import computer as C
        same = '{"eylem": "click", "x": 5, "y": 5, "dusunce": "a"}'
        with mock.patch.object(C, "vision_backend", return_value=("ollama", "x")),                 mock.patch.object(C, "screenshot", return_value=("b64", 1.0, (1280, 720))),                 mock.patch.object(C, "foreground_title", return_value="Not Defteri"),                 mock.patch.object(C, "run_step", return_value="ok") as rs,                 mock.patch.object(C, "ask_vision", return_value=same),                 mock.patch.object(C.time, "sleep"):
            out = C.ComputerAgent(max_steps=10).run("x")
        self.assertIn("tekrar", out)
        self.assertEqual(rs.call_count, 1)          # aynı yazma bir kez yapıldı, sonra durdu

    def test_agent_never_types_into_jarvis_window(self):
        from core import computer as C
        with mock.patch.object(C, "vision_backend", return_value=("ollama", "x")),                 mock.patch.object(C, "screenshot", return_value=("b64", 1.0, (1280, 720))),                 mock.patch.object(C, "foreground_title", return_value="JARVIS"),                 mock.patch.object(C, "run_step", return_value="ok") as rs,                 mock.patch.object(C, "ask_vision", side_effect=[
                    '{"eylem": "type", "metin": "merhaba"}', '{"eylem": "open", "metin": "Not Defteri"}',
                    '{"eylem": "done", "metin": "Açtım."}']),                 mock.patch.object(C.time, "sleep"):
            out = C.ComputerAgent().run("x")
        self.assertEqual(out, "Açtım.")
        self.assertEqual(rs.call_args_list[0].args[0]["eylem"], "open")
        self.assertEqual(rs.call_count, 1)

    def test_agent_does_not_type_before_targeting(self):
        from core import computer as C
        with mock.patch.object(C, "vision_backend", return_value=("ollama", "x")),                 mock.patch.object(C, "screenshot", return_value=("b64", 1.0, (1280, 720))),                 mock.patch.object(C, "foreground_title", return_value=""),                 mock.patch.object(C, "list_windows", return_value=[]),                 mock.patch.object(C, "run_step", return_value="ok") as rs,                 mock.patch.object(C, "ask_vision", side_effect=[
                    '{"eylem": "type", "metin": "Not Defteri"}', '{"eylem": "ask", "metin": "?"}']),                 mock.patch.object(C.time, "sleep"):
            C.ComputerAgent().run("x")
        self.assertEqual(rs.call_count, 0)

    def test_no_vision_model_message(self):
        from core import computer as C
        with mock.patch.object(C, "vision_backend", return_value=(None, "görsel model lazım")):
            self.assertEqual(C.ComputerAgent().start("x"), "görsel model lazım")


if __name__ == "__main__":
    unittest.main()
