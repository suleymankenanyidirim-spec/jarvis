"""v3.4: model seçimi, Claude istemcisi, bütçe sigortası. Gerçek ağ çağrısı yapılmaz (sahte istemci / sahte Ollama)."""
import json
import os
import sys
import tempfile
import threading
import types
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

for _name in ("requests", "serial"):            # CI'de kurulu değil
    try:
        __import__(_name)
    except ImportError:
        sys.modules[_name] = types.ModuleType(_name)
if not hasattr(sys.modules["requests"], "post"):
    sys.modules["requests"].post = None

from core import brain as brain_mod, claude, events, router, spending  # noqa: E402
from core.brain import JarvisBrain  # noqa: E402
from core.memory import MemoryStore  # noqa: E402

try:
    import anthropic
except ImportError:
    anthropic = None


def usage(i=0, o=0, read=0, write=0, iterations=None):
    return NS(input_tokens=i, output_tokens=o, cache_read_input_tokens=read, cache_creation_input_tokens=write,
              iterations=iterations)


def reply(text="", tools=(), model="claude-haiku-5-5", stop=None, use=None):
    content = [NS(type="thinking", thinking="", signature="imza")]
    if text:
        content.append(NS(type="text", text=text))
    content += [NS(type="tool_use", id=f"tu_{i}", name=n, input=a) for i, (n, a) in enumerate(tools)]
    return NS(content=content, model=model, usage=use or usage(1000, 100),
              stop_reason=stop or ("tool_use" if tools else "end_turn"))


class FakeClient:
    """messages.create (Haiku) ve beta.messages.create (Sonnet) çağrılarını kaydeder."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []
        self.messages = NS(create=lambda **kw: self._create(False, kw))
        self.beta = NS(messages=NS(create=lambda **kw: self._create(True, kw)))

    def _create(self, beta, kw):
        self.calls.append((beta, dict(kw, messages=list(kw["messages"]))))
        out = self.replies.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


class FakeOllama:
    def __init__(self, *texts):
        self.texts = list(texts)
        self.payloads = []

    def __call__(self, url, json=None, timeout=None, stream=False):
        self.payloads.append(json)
        item = self.texts.pop(0)
        if isinstance(item, Exception):
            raise item
        return _Resp(item)


class _Resp:
    def __init__(self, text):
        self.text = text
        self.read = 0

    def raise_for_status(self):
        pass

    def json(self):
        return {"message": {"role": "assistant", "content": self.text}}

    def iter_lines(self):
        for word in self.text.split(" "):
            self.read += 1
            yield json.dumps({"message": {"content": word + " "}, "done": False}).encode()
        yield json.dumps({"message": {"content": ""}, "done": True}).encode()

    def close(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.ledger = self.dir / "harcama.json"
        self.now = datetime(2026, 12, 18, 12, 0)
        events.drain()
        self.addCleanup(events.drain)
        stub = mock.patch.dict(sys.modules, {} if anthropic else {"anthropic": NS(AnthropicError=type("AnthropicError", (Exception,), {}))})
        for p in (stub, mock.patch.object(spending, "data_path", lambda *a: self.dir.joinpath(*a)),
                  mock.patch.object(spending, "_now", lambda: self.now),
                  mock.patch.object(claude, "_installed", return_value=True),
                  mock.patch("core.providers.brain_provider", return_value="ollama"),
                  mock.patch.dict(os.environ, {"JARVIS_NO_CLOUD": "", "ANTHROPIC_API_KEY": "test-anahtar"})):
            p.start()
            self.addCleanup(p.stop)

    def claude(self, *replies):
        client = FakeClient(*replies)
        p = mock.patch.object(claude, "_get_client", return_value=client)
        p.start()
        self.addCleanup(p.stop)
        return client

    def ollama(self, *texts):
        fake = FakeOllama(*texts)
        p = mock.patch.object(brain_mod.requests, "post", fake)
        p.start()
        self.addCleanup(p.stop)
        return fake

    def brain(self):
        b = JarvisBrain.__new__(JarvisBrain)
        b.memory = MemoryStore(self.dir / "m.db")
        b.tools = mock.Mock()
        b.tools.web.should_search.return_value = False
        b.tools.execute.return_value = "araç sonucu"
        b._ollama_slots = threading.Semaphore(1)
        b._tool_ctx = threading.local()
        return b

    def spend(self, tl):
        self.ledger.write_text(json.dumps({"2026-12": {"tl": tl, "usd": tl / 51.4}}), encoding="utf-8")


class RulesTest(unittest.TestCase):
    def test_levels(self):
        for level, explicit, texts in (
                (0, False, ("merhaba nasılsın", "chrome'u aç", "kod klasörünü aç", "yarın 8'de hatırlat",
                            "sesi yüzde 30 yap", "Sonnet'e ne kadar harcadım", "Claude ile cevap ver")),
                (1, False, ("Python ile dosya okuyan kod yaz", "Arduino ile ESP32'yi karşılaştır", "x" * 401,
                            "bu verileri analiz et")),
                (1, True, ("Haiku'ya sor: evren neden genişliyor", "haikuya danış", "daha akıllı düşün")),
                (2, True, ("Derin düşün: hangi motoru almalıyım", "Sonnet'e sor", "DERİN DÜŞÜN"))):
            for text in texts:
                self.assertEqual(router.wanted_level(text), (level, explicit), text)

    def test_uncertain_marker(self):
        for t in ("[EMİN DEĞİLİM]", "Emin değilim.", "**[EMIN DEGILIM]**"):
            self.assertTrue(router.is_uncertain(t), t)
        for t in ("Eminim.", "Merhaba", "Bundan emin değilim demek zor", ""):
            self.assertFalse(router.is_uncertain(t), t)


class SpendingTest(Base):
    def test_cost_from_all_usage_fields(self):
        self.assertAlmostEqual(spending.cost_usd("claude-haiku-5-5", usage(50_000, 10_000, 20_000, 8_000)),
                               0.005 + 0.005 + 0.0002 + 0.001)
        self.assertAlmostEqual(spending.cost_usd("claude-sonnet-5-5", usage(1_000_000, 1_000_000)), 12.0)
        self.assertAlmostEqual(spending.cost_usd("claude-haiku-5-5", usage(100_001)), 100_001 * 0.5 / 1e6)

    def test_record_and_summary(self):
        self.assertIn("hiç harcama yapmadın", spending.summary())
        tl = spending.record("claude-sonnet-5-5", usage(100_000, 10_000))
        self.assertAlmostEqual(tl, 0.3 * 51.4)
        spending.record("claude-haiku-5-5", usage(1000, 100))
        row = json.loads(self.ledger.read_text("utf-8"))["2026-12"]["modeller"]["claude-sonnet-5-5"]
        self.assertEqual((row["input"], row["output"], row["cagri"]), (100_000, 10_000, 1))
        text = spending.summary()
        self.assertIn("15,4", text)
        self.assertIn("Haiku 1 çağrı, Sonnet 1 çağrı", text)

    def test_fallback_attempts_use_their_own_price(self):
        attempts = [NS(type="message", model="claude-sonnet-5-5", **vars(usage(1000, 0))),
                    NS(type="fallback_message", model="claude-opus-4-8", **vars(usage(1000, 1000)))]
        tl = spending.record("claude-opus-4-8", usage(1000, 1000, iterations=attempts))
        self.assertAlmostEqual(tl, (0.002 + 0.030) * 51.4)

    def test_warn_once_then_block_until_next_month(self):
        self.spend(199.99)
        spending.record("claude-haiku-5-5", usage(10_000, 1000))
        spending.record("claude-haiku-5-5", usage(10_000, 1000))
        said = [v for k, v in events.drain() if k == "SAY"]
        self.assertEqual(len(said), 1)
        self.assertIn("200 lira", said[0])
        self.assertEqual(spending.blocked(), "")
        spending.record("claude-sonnet-5-5", usage(500_000))        # 51,4 TL
        spending.record("claude-haiku-5-5", usage(10_000))
        self.assertEqual(len([1 for k, _ in events.drain() if k == "SAY"]), 1)
        self.assertIn("250 TL", spending.blocked())
        self.now = datetime(2027, 1, 1)
        self.assertEqual(spending.blocked(), "")

    def test_broken_file_keeps_cloud_closed(self):
        self.ledger.write_text("{bozuk", encoding="utf-8")
        self.assertIn("okunamıyor", spending.blocked())
        self.assertIn("okuyamadım", spending.summary())
        self.assertEqual(self.ledger.read_text("utf-8"), "{bozuk")

    def test_sonnet_daily_limit(self):
        self.assertEqual(spending.reserve_sonnet("a"), "a")
        self.assertEqual(spending.reserve_sonnet("a"), "a")          # yeniden denenen görev bir kez sayılır
        self.assertTrue(spending.reserve_sonnet() and spending.reserve_sonnet())
        self.assertIsNone(spending.reserve_sonnet())
        spending.release_sonnet("a")
        self.assertEqual(spending.sonnet_left(), 1)
        self.now = datetime(2026, 12, 19)
        self.assertEqual(spending.sonnet_left(), 3)


class ClientTest(Base):
    MSGS = [{"role": "system", "content": "Sen JARVIS'sin."},
            {"role": "system", "content": "ŞU AN CEVAP VEREN BEYİN: YEREL (qwen3:8b / Ollama)\nSaat 12:00\nuser: wifi şifrem abcdef123456789"},
            {"role": "user", "content": "selam"}]
    TOOLS = [{"type": "function", "function": {"name": "web_search", "description": "ara",
                                               "parameters": {"type": "object", "properties": {}}}}]

    def test_haiku_request(self):
        c = self.claude(reply("Selam!"))
        out = claude.chat(claude.HAIKU, [dict(m) for m in self.MSGS], self.TOOLS)
        self.assertEqual((out["content"], out["model"]), ("Selam!", "HAIKU"))
        beta, kw = c.calls[0]
        self.assertFalse(beta)
        self.assertEqual((kw["model"], kw["output_config"]), ("claude-haiku-5-5", {"effort": "low"}))
        for absent in ("fallbacks", "betas", "temperature", "tool_choice", "thinking"):
            self.assertNotIn(absent, kw)
        self.assertEqual(kw["system"][0]["cache_control"], {"type": "ephemeral"})    # araç listesi + kişilik
        self.assertNotIn("cache_control", kw["system"][1])                           # saat, hafıza: değişken
        self.assertIn("BEYİN: HAIKU", kw["system"][1]["text"])
        self.assertNotIn("abcdef123456789", kw["system"][1]["text"])
        self.assertIn("Saat 12:00", kw["system"][1]["text"])
        self.assertEqual(kw["tools"][0]["name"], "web_search")

    def test_sonnet_request_has_fallback(self):
        c = self.claude(reply("Tamam", model="claude-sonnet-5-5"))
        self.assertEqual(claude.chat(claude.SONNET, [dict(m) for m in self.MSGS])["model"], "SONNET")
        beta, kw = c.calls[0]
        self.assertTrue(beta)
        self.assertEqual((kw["fallbacks"], kw["betas"]), ("default", ["server-side-fallback-2026-07-01"]))
        self.assertEqual(kw["output_config"], {"effort": "medium"})

    def test_refusal_empty_and_truncated_tool(self):
        self.claude(reply("yarım", stop="refusal"), reply(""), reply("", [("open_url", {})], stop="max_tokens"))
        for part in ("reddetti", "boş cevap", "boş cevap"):
            with self.assertRaisesRegex(claude.ClaudeError, part):
                claude.chat(claude.HAIKU, [dict(m) for m in self.MSGS])
        self.assertEqual(json.loads(self.ledger.read_text("utf-8"))["2026-12"]["modeller"]["claude-haiku-5-5"]["cagri"], 3)

    def test_no_request_without_key_or_budget(self):
        c = self.claude()
        self.spend(250)
        with self.assertRaisesRegex(claude.ClaudeError, "250 TL"):
            claude.ask_text("x")
        self.ledger.unlink()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            with self.assertRaisesRegex(claude.ClaudeError, "ANTHROPIC_API_KEY"):
                claude.ask_text("x")
        self.assertEqual(c.calls, [])

    @unittest.skipUnless(anthropic, "anthropic kurulu değil")
    def test_error_reasons_are_turkish(self):
        import httpx
        req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

        def status(cls, code, text="x"):
            return cls(text, response=httpx.Response(code, request=req), body=None)
        for exc, part in ((anthropic.APIConnectionError(request=req), "internet"),
                          (anthropic.APITimeoutError(request=req), "zamanında"),
                          (status(anthropic.AuthenticationError, 401), "anahtarı geçersiz"),
                          (status(anthropic.RateLimitError, 429), "istek sınırı"),
                          (status(anthropic.BadRequestError, 400, "credit balance is too low"), "kredi"),
                          (status(anthropic.InternalServerError, 500), "yoğun")):
            self.claude(exc)
            with self.assertRaisesRegex(claude.ClaudeError, part):
                claude.ask_text("x")

    @unittest.skipUnless(anthropic, "anthropic kurulu değil")
    def test_real_sdk_builds_the_request(self):
        """Gerçek SDK, sahte HTTP: parametre adları ve başlıklar doğru mu?"""
        import httpx
        seen = []

        def handler(request):
            seen.append(request)
            model = json.loads(request.content)["model"]
            return httpx.Response(200, json={
                "id": "msg_1", "type": "message", "role": "assistant", "model": model, "stop_reason": "end_turn",
                "stop_sequence": None, "content": [{"type": "text", "text": "ok"}],
                "usage": {"input_tokens": 10, "output_tokens": 2}})
        sdk = anthropic.Anthropic(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        with mock.patch.object(claude, "_get_client", return_value=sdk):
            for level in (claude.HAIKU, claude.SONNET):
                self.assertEqual(claude.chat(level, [dict(m) for m in self.MSGS], self.TOOLS)["content"], "ok")
        self.assertNotIn("fallbacks", json.loads(seen[0].content))
        self.assertEqual(json.loads(seen[1].content)["fallbacks"], "default")
        self.assertIn("server-side-fallback-2026-07-01", seen[1].headers["anthropic-beta"])


class BrainTest(Base):
    def test_chat_stays_local(self):
        c, o = self.claude(), self.ollama("Merhaba efendim.")
        b = self.brain()
        self.assertEqual(b.ask("merhaba"), "Merhaba efendim.")
        self.assertEqual((b.answered_by(), c.calls), ("YEREL", []))
        self.assertIn("EMİN DEĞİLİM", o.payloads[0]["messages"][1]["content"])

    def test_no_key_changes_nothing(self):
        o = self.ollama("Merhaba.", "kod")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            b = self.brain()
            b.ask("merhaba")
            self.assertEqual(b.ask("python ile kod yaz"), "kod")        # otomatik seçimde sessizce yerel
        self.assertNotIn("EMİN DEĞİLİM", json.dumps(o.payloads, ensure_ascii=False))

    def test_tool_loop_runs_same_tools_and_returns_thinking(self):
        first = reply("", [("get_system_info", {})])
        c = self.claude(first, reply("İşlemci serin."))
        self.ollama()
        b = self.brain()
        self.assertEqual(b.ask("sistem bilgilerini analiz et"), "İşlemci serin.")
        b.tools.execute.assert_called_once_with("get_system_info", {})
        self.assertEqual(b.answered_by(), "HAIKU")
        msgs = c.calls[1][1]["messages"]
        self.assertEqual(msgs[1]["content"], first.content)              # düşünme bloğu aynen
        self.assertEqual((msgs[2]["content"][0]["tool_use_id"], msgs[2]["content"][0]["content"]),
                         ("tu_0", "araç sonucu"))
        self.assertEqual(c.calls[0][1]["system"], c.calls[1][1]["system"])
        self.assertEqual(c.calls[0][1]["tools"], c.calls[1][1]["tools"])

    def test_phone_restriction_holds_in_cloud(self):
        c = self.claude(reply("", [("computer_task", {"goal": "x"})]), reply("PC'den yapmalısın."))
        self.ollama()
        b = self.brain()
        b.ask("Haiku'ya sor: bilgisayarımı düzenler mi", source="phone")
        b.tools.execute.assert_not_called()
        self.assertNotIn("computer_task", [t["name"] for t in c.calls[0][1]["tools"]])
        self.assertIn("ARAÇ_ENGELLİ", str(c.calls[1][1]["messages"]))

    def test_uncertain_answer_escalates_once(self):
        c = self.claude(reply("1687'de yayımlandı."))
        self.ollama("[EMİN DEĞİLİM]")
        b = self.brain()
        self.assertEqual(b.ask("principia hangi yıl çıktı"), "1687'de yayımlandı.")
        self.assertEqual((b.answered_by(), len(c.calls)), ("HAIKU", 1))

    def test_uncertain_but_claude_fails_asks_local_again(self):
        self.claude(claude.ClaudeError("x"))
        o = self.ollama("[EMİN DEĞİLİM]", "Sanırım 1687.")
        b = self.brain()
        self.assertEqual(b.ask("principia hangi yıl çıktı"), "Sanırım 1687.")
        self.assertNotIn("EMİN DEĞİLİM", json.dumps(o.payloads[1], ensure_ascii=False))

    def test_stream_hides_marker(self):
        self.claude(reply("1687'de."))
        self.ollama("[EMİN DEĞİLİM] uzun uzun devam eden metin")
        b = self.brain()
        out = list(b.ask_stream("principia hangi yıl çıktı"))
        self.assertEqual([e["type"] for e in out], ["tool", "token", "done"])
        self.assertEqual(out[-1]["reply"], "1687'de.")
        self.assertNotIn("EMİN", json.dumps(out, ensure_ascii=False))
        self.assertTrue(b._ollama_slots.acquire(blocking=False))         # kilit bırakıldı

    def test_stream_normal_answer_is_complete(self):
        self.claude()
        for text in ("Merhaba efendim nasılsınız", "Emin"):
            self.ollama(text)
            out = list(self.brain().ask_stream("merhaba"))
            self.assertEqual("".join(e["text"] for e in out if e["type"] == "token").strip(), text)

    def test_explicit_failure_is_explained(self):
        self.claude(claude.ClaudeError("internet bağlantısı yok"))
        self.ollama("Yerel cevap.")
        b = self.brain()
        out = list(b.ask_stream("Sonnet'e sor: gökyüzü niye mavi"))
        text = "Sonnet'e soramadım: internet bağlantısı yok. Yerel modelle cevaplıyorum. Yerel cevap."
        self.assertEqual(out[-1]["reply"], text)
        self.assertEqual("".join(e["text"] for e in out if e["type"] == "token").strip(), text)
        self.assertEqual(spending.sonnet_left(), 3)                      # cevap gelmedi, hak geri verildi
        self.assertEqual(b.answered_by(), "YEREL")

    def test_sonnet_quota_falls_to_haiku(self):
        sonnet = [reply("s", model="claude-sonnet-5-5") for _ in range(3)]
        c = self.claude(*sonnet, reply("h"))
        self.ollama()
        b = self.brain()
        answers = [b.ask(f"derin düşün: soru {i}") for i in range(4)]
        self.assertEqual(answers[:3], ["s"] * 3)
        self.assertIn("Sonnet hakkı doldu", answers[3])
        self.assertEqual([beta for beta, _ in c.calls], [True, True, True, False])

    def test_budget_limit_keeps_everything_local(self):
        self.spend(250)
        c = self.claude()
        self.ollama("yerel", "yerel", "yerel")
        b = self.brain()
        self.assertEqual(b.ask("python kodu yaz"), "yerel")
        self.assertIn("250 TL", b.ask("derin düşün bunu"))
        with mock.patch("core.providers.brain_provider", return_value="anthropic"):
            self.assertEqual(b.ask("merhaba"), "yerel")                  # elle seçilmiş Claude da durur
        self.assertEqual(c.calls, [])

    def test_ollama_down_message(self):
        ConnectionError_ = type("ConnectionError", (Exception,), {})
        self.claude(claude.ClaudeError("internet bağlantısı yok"))
        self.ollama(ConnectionError_(), ConnectionError_())
        b = self.brain()
        with self.assertRaisesRegex(brain_mod.LocalModelError, "Ollama kapalı.*Haiku'ya sor"):
            b.ask("merhaba")
        with self.assertRaisesRegex(brain_mod.LocalModelError, "Ollama kapalı.*internet bağlantısı yok"):
            b.ask("python kodu yaz")

    def test_spending_question_is_direct(self):
        c, b = self.claude(), self.brain()
        self.assertIn("hiç harcama", b.ask("bu ay ne kadar harcadım?"))
        self.assertEqual((b.answered_by(), c.calls), ("", []))

    def test_planned_task_uses_sonnet_for_plan_and_result(self):
        plan = json.dumps({"title": "t", "steps": [{"title": "a", "kind": "reason", "prompt": "düşün"}]})
        c = self.claude(reply(plan, model="claude-sonnet-5-5"), reply("ara"), reply("SONUÇ", model="claude-sonnet-5-5"))
        self.ollama()
        b = self.brain()
        b.tasks = mock.Mock()
        b.planner = brain_mod.TaskPlanner(b._local_chat_text)
        self.assertEqual(b._execute_planned("t", "hedef", task_id="7"), "SONUÇ")
        self.assertEqual([beta for beta, _ in c.calls], [True, False, True])
        self.assertEqual(spending.sonnet_left(), 2)
        self.assertNotIn("tools", c.calls[0][1])

    def test_council_goes_through_budget(self):
        from core.council import AICouncil
        self.claude(reply("uzman görüşü"))
        council = AICouncil(lambda p: p)
        self.assertEqual(council._anthropic("soru"), "uzman görüşü")
        self.assertTrue(self.ledger.exists())
        self.spend(250)
        self.assertEqual([k for k, v in council.available().items() if v], ["ollama"])


try:
    from core import phone_server as ps
except ImportError:
    ps = None


@unittest.skipUnless(ps, "flask kurulu değil")
class PhoneTest(Base):
    def test_model_label(self):
        H = {"X-Jarvis-Token": "tok"}
        self.claude(reply("bir"), reply("iki"))
        self.ollama("üç")
        with mock.patch.object(ps, "load_token", return_value="tok"):
            c = ps.PhoneServer(self.brain()).app.test_client()
        self.assertEqual(c.post("/api/ask", json={"text": "python kodu yaz"}, headers=H).get_json()["model"], "HAIKU")
        body = c.post("/api/ask_stream", json={"text": "python kodu yaz"}, headers=H).get_data(as_text=True)
        self.assertIn('"model"', body)
        self.assertIn("HAIKU", body)
        self.assertEqual(c.post("/api/ask", json={"text": "merhaba"}, headers=H).get_json()["model"], "YEREL")


if __name__ == "__main__":
    unittest.main()
