"""v3.6: telefon kamerasından görme (/api/vision). Ollama ve Claude sahtedir, gerçek ağ çağrısı yapılmaz."""
import base64
import io
import unittest
from unittest import mock

from tests.test_brain import BrainTestBase, FakeResponse      # sahte requests kurar
from core import claude, sight

try:
    from PIL import Image
except ImportError:             # CI yalnızca flask kurar
    Image = None
try:
    import flask  # noqa: F401
    from core import phone_server as ps
except ImportError:
    ps = None

WANT, OTHER = {"name": "qwen3-vl:8b"}, {"name": "qwen2.5vl:7b", "capabilities": ["completion", "vision"]}
CHAT = {"name": "qwen3:8b", "capabilities": ["completion", "tools"]}


def jpeg(width=64, height=48, fmt="JPEG", **kwargs):
    out = io.BytesIO()
    Image.new("RGB", (width, height), "red").save(out, fmt, **kwargs)
    return base64.b64encode(out.getvalue()).decode()


@unittest.skipIf(Image is None, "Pillow kurulu değil")
class PrepareTest(unittest.TestCase):
    @staticmethod
    def open(b64):
        return Image.open(io.BytesIO(base64.b64decode(b64)))

    def test_long_side_is_1024(self):
        self.assertEqual(self.open(sight.prepare(jpeg(3000, 1500))).size, (1024, 512))
        self.assertEqual(self.open(sight.prepare("data:image/jpeg;base64," + jpeg(640, 480))).size, (640, 480))

    def test_exif_is_removed(self):
        exif = Image.Exif()
        exif[0x010E] = "ev adresi"
        self.assertEqual(len(self.open(sight.prepare(jpeg(exif=exif))).getexif()), 0)

    def test_bad_images(self):
        big = base64.b64encode(b"x" * (2 * 1024 * 1024 + 10)).decode()
        for image, status in (("", 400), (None, 400), ("%%%", 400), (base64.b64encode(b"metin").decode(), 400),
                              (jpeg(fmt="PNG"), 400), (big, 413)):
            with self.assertRaises(sight.SightError) as ctx:
                sight.prepare(image)
            self.assertEqual(ctx.exception.status, status)
        with mock.patch.object(sight, "MAX_PIXELS", 100), self.assertRaises(sight.SightError):
            sight.prepare(jpeg())


class SightBase(BrainTestBase):
    """models: Ollama'da kurulu modeller; local: yerel cevap (istisna olabilir); haiku: Claude cevabı (istisna olabilir)."""

    def look(self, question="ne görüyorsun", models=(WANT, CHAT), local="yerel cevap", haiku="haiku cevabı", off="", **cfg):
        tags = FakeResponse()
        tags.json = lambda: {"models": list(models)}
        self.get = mock.Mock(return_value=tags)
        self.post = mock.Mock(side_effect=local if isinstance(local, Exception) else None,
                              return_value=FakeResponse({"content": local}))
        self.haiku = mock.Mock(side_effect=haiku if isinstance(haiku, Exception) else None, return_value=haiku)
        with mock.patch.object(sight.requests, "get", self.get), mock.patch.object(sight.requests, "post", self.post), \
                mock.patch.object(sight, "_cfg", side_effect=lambda n, d: cfg.get(n, d)), \
                mock.patch.object(claude, "unavailable", return_value=off), \
                mock.patch.object(claude, "ask_text", self.haiku), \
                mock.patch.object(sight, "prepare", side_effect=lambda image: image):
            return self.brain.see("KARE", question, "phone-a")


class RouteTest(SightBase):
    def test_local_first(self):
        self.assertEqual(self.look(), "yerel cevap")
        self.assertEqual(self.brain.answered_by(), "YEREL")
        sent = self.post.call_args.kwargs["json"]
        self.assertEqual((sent["model"], sent["messages"][0]["images"]), ("qwen3-vl:8b", ["KARE"]))
        self.assertIn("yüzünden kim olduklarını", sent["messages"][0]["content"])
        self.haiku.assert_not_called()

    def test_haiku_when_local_is_missing_or_fails(self):
        for kwargs in ({"models": (CHAT,)}, {"local": OSError()}, {"local": ""}, {"models": (CHAT, OTHER)}):
            self.assertEqual(self.look(**kwargs), "haiku cevabı", kwargs)
            self.assertEqual(self.brain.answered_by(), "HAIKU")
        self.assertEqual(self.haiku.call_args.kwargs["image_b64"], "KARE")
        self.assertIn("yüzünden kim olduklarını", self.haiku.call_args.args[0])

    def test_detail_goes_to_haiku(self):
        for q in ("Detaylı bak", "ayrıntılı anlat", "Haiku'ya sor bu ne"):
            self.assertEqual(self.look(q), "haiku cevabı", q)
            self.post.assert_not_called()
        out = self.look("detaylı bak", off="bütçe doldu")
        self.assertIn("bütçe doldu", out)
        self.assertIn("yerel cevap", out)

    def test_other_local_model_is_last(self):
        self.assertEqual(self.look(models=(CHAT, OTHER), off="anahtar yok"), "yerel cevap")
        self.assertEqual(self.post.call_args.kwargs["json"]["model"], "qwen2.5vl:7b")

    def test_cloud_can_be_disabled(self):
        for cfg in ({"VISION_CLOUD": False}, {"ROUTER_ENABLED": False}):
            with self.assertRaises(sight.SightError):
                self.look(models=(CHAT,), **cfg)
            self.haiku.assert_not_called()

    def test_error_explains_both_reasons(self):
        with self.assertRaises(sight.SightError) as ctx:
            self.look(models=(CHAT,), off="Claude anahtarı girilmemiş")
        self.assertIn("ollama pull qwen3-vl:8b", str(ctx.exception))
        self.assertIn("anahtarı girilmemiş", str(ctx.exception))
        with self.assertRaises(sight.SightError) as ctx:
            self.look(models=(), haiku=claude.ClaudeError("internet yok"))
        self.assertIn("internet yok", str(ctx.exception))
        self.assertEqual(self.brain.memory.history("phone-a"), [])          # başarısız soru geçmişe yazılmaz

    def test_slot_is_released_and_busy_goes_to_haiku(self):
        self.look(local=OSError())
        self.assertTrue(self.brain._acquire_slot(blocking=False))           # hata sonrası kilit kalmadı
        self.assertEqual(self.look(VISION_WAIT=0.01), "haiku cevabı")
        self.post.assert_not_called()
        self.brain._release_slot()


class HistoryTest(SightBase):
    def test_question_and_answer_are_remembered_without_image(self):
        self.look("ne görüyorsun\n(Yerel tanıma: fincan, masa)", local="Masada kırmızı bir fincan var.")
        rows = [(m["role"], m["content"]) for m in self.brain.memory.history("phone-a")]
        self.assertEqual(rows, [("user", "[Kamera] ne görüyorsun"), ("assistant", "Masada kırmızı bir fincan var.")])
        with self.patch_post([FakeResponse({"content": "Kırmızı bir fincan gördüm."})]):
            self.brain.ask("az önce ne gördün", session_id="phone-a", source="phone")
        self.assertIn("kırmızı bir fincan", str(self.posts[0]["payload"]["messages"]))


@unittest.skipIf(ps is None, "flask kurulu değil")
class EndpointTest(unittest.TestCase):
    def setUp(self):
        self.brain = mock.Mock()
        self.brain.see.return_value = "Bir fincan."
        self.brain.answered_by.return_value = "YEREL"
        with mock.patch.object(ps, "load_token", return_value="anahtar"):
            self.c = ps.PhoneServer(self.brain).app.test_client()

    def post(self, body, token="anahtar"):
        return self.c.post("/api/vision", json=body, headers={"X-Jarvis-Token": token} if token else {})

    def test_answer(self):
        r = self.post({"image": "abc", "question": " bu ne ", "session_id": "phone-x"})
        self.assertEqual(r.get_json(), {"reply": "Bir fincan.", "session_id": "phone-x", "model": "YEREL"})
        self.brain.see.assert_called_once_with("abc", "bu ne", session_id="phone-x", source="phone")

    def test_token_is_required(self):
        for token in (None, "yanlis"):
            self.assertEqual(self.post({"image": "abc"}, token).status_code, 401)
        self.brain.see.assert_not_called()

    def test_too_large_body_is_refused_early(self):
        self.assertEqual(self.post({"image": "a" * (3 * 1024 * 1024)}).status_code, 413)
        self.brain.see.assert_not_called()

    def test_errors(self):
        self.brain.see.side_effect = sight.SightError("Görüntü okunamadı", 400)
        r = self.post({"image": "abc"})
        self.assertEqual((r.status_code, r.get_json()["error"]), (400, "Görüntü okunamadı"))
        self.brain.see.side_effect = ValueError("iç ayrıntı")
        r = self.post({"image": "abc"})
        self.assertEqual(r.status_code, 500)
        self.assertNotIn("iç ayrıntı", r.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
