"""v3.3: şema 4, anlam araması, otomatik çıkarım, olay özeti, profil. Ollama hiç çağrılmaz (sahte cevaplar)."""
import json
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

for _name in ("requests", "serial"):            # CI'de kurulu değil; ağ çağrıları zaten taklit edilir
    try:
        __import__(_name)
    except ImportError:
        sys.modules[_name] = types.ModuleType(_name)
if not hasattr(sys.modules["requests"], "post"):
    sys.modules["requests"].post = None

from core import brain as brain_mod          # noqa: E402
from core.brain import JarvisBrain  # noqa: E402
from core.embedder import Embedder, cosine, normalize, pack, unpack  # noqa: E402
from core.memory import SCHEMA_VERSION, MemoryStore  # noqa: E402
from core.memory_keeper import MemoryKeeper, is_sensitive, trim_words  # noqa: E402


class FakeEmbedder:
    """Metni konu kelimelerine göre 3 boyutlu vektöre çevirir."""
    model = "sahte"
    TOPICS = (("köpek", "evcil", "pamuk"), ("araba", "otomobil"), ("kahve", "içecek"))

    def __init__(self, ok=True):
        self.ok = ok
        self.calls = []

    def available(self):
        return self.ok

    def encode(self, texts, timeout=None):
        self.calls.append(list(texts))
        if not self.ok:
            return None
        return [normalize([float(any(w in t.lower() for w in words)) for words in self.TOPICS] + [0.01])
                for t in texts]

    def encode_one(self, text):
        out = self.encode([text])
        return out[0] if out else None


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "m.db"
        self.mem = MemoryStore(self.path)
        self.now = datetime.now()
        self.replies = []
        self.prompts = []

    def ask(self, prompt, schema=None):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if reply is None or isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)

    def keeper(self, **kw):
        opts = dict(profile=False, events=False, now=lambda: self.now)
        opts.update(kw)
        return MemoryKeeper(self.mem, self.ask, **opts)

    def say(self, text, role="user", ago=600, session="hud", source="hud"):
        self.mem.save_message(role, text, session, source)
        at = (self.now - timedelta(seconds=ago)).astimezone(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE messages SET created_at=? WHERE id=(SELECT MAX(id) FROM messages)", (at,))
        db.close()

    @staticmethod
    def facts(*items):
        return {"bilgiler": [{"bilgi": b, "tur": t, "eski_id": e} for b, t, e in items]}

    def contents(self):
        return [m["content"] for m in self.mem.list_memories()]


class MigrationTest(unittest.TestCase):
    def test_v3_database_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "eski.db"
            db = sqlite3.connect(path)
            db.executescript("""
                CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, content TEXT NOT NULL,
                    created_at TEXT NOT NULL, session_id TEXT NOT NULL DEFAULT 'hud', source TEXT NOT NULL DEFAULT 'hud');
                CREATE TABLE memories(id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, norm TEXT NOT NULL DEFAULT '');
                INSERT INTO messages(role, content, created_at) VALUES('user', 'selam', '2026-11-01T10:00:00+00:00');
                INSERT INTO memories(content, created_at, active, norm) VALUES('Renk mavi', '2026-11-01', 1, 'renk mavi');
                INSERT INTO memories(content, created_at, active, norm) VALUES('Silinmiş', '2026-11-01', 0, 'silinmiş');
                PRAGMA user_version = 3;""")
            db.close()
            for _ in range(2):                              # iki kez açmak zararsız
                mem = MemoryStore(path)
            self.assertEqual(mem.schema_version(), SCHEMA_VERSION)
            self.assertEqual(SCHEMA_VERSION, 4)
            self.assertEqual(mem.list_memories(), [{"id": 1, "content": "Renk mavi", "created_at": "2026-11-01",
                                                   "kind": "genel", "source": "elle", "updated_at": "2026-11-01"}])
            self.assertEqual(mem.recent_messages(5), [("user", "selam")])


class SemanticSearchTest(Base):
    def setUp(self):
        super().setUp()
        self.mem.save_memory("Kullanıcının Pamuk adında bir köpeği var")
        self.mem.save_memory("Kullanıcı sabahları kahve içer")

    def test_finds_by_meaning(self):
        self.mem.use_embedder(FakeEmbedder())
        self.assertEqual(self.mem.embed_missing(), 2)
        self.assertEqual(self.mem.embed_missing(), 0)
        self.assertEqual(self.mem.relevant_memories("evcil hayvanım"), ["Kullanıcının Pamuk adında bir köpeği var"])

    def test_falls_back_to_keywords(self):
        before = self.mem.relevant_memories("kahve")
        emb = FakeEmbedder()
        self.mem.use_embedder(emb)
        self.mem.embed_missing()
        emb.ok = False
        self.assertEqual(self.mem.relevant_memories("kahve"), before)
        self.assertEqual(self.mem.embed_missing(), 0)

    def test_edit_clears_vector_and_model_change_resets(self):
        self.mem.use_embedder(FakeEmbedder())
        self.mem.embed_missing()
        mid = self.mem.list_memories()[0]["id"]
        self.mem.update_memory(mid, "Kullanıcı araba sever")
        self.assertEqual(self.mem.embed_missing(), 1)
        other = FakeEmbedder()
        other.model = "baska"
        self.mem.use_embedder(other)
        self.assertEqual(self.mem.embed_missing(), 2)

    def test_recall_question_adds_events(self):
        self.mem.add_memory("12 Aralık 2026: Kask konuşuldu.", kind="olay", source="otomatik")
        self.assertIn("12 Aralık 2026: Kask konuşuldu.", self.mem.build_context("dün ne konuştuk")[0])
        self.assertNotIn("12 Aralık 2026: Kask konuşuldu.", self.mem.build_context("merhaba")[0])


class EmbedderTest(unittest.TestCase):
    def response(self, status=200, data=None):
        r = mock.Mock(status_code=status)
        r.json.return_value = data or {}
        return r

    def test_request_and_vectors(self):
        post = mock.Mock(return_value=self.response(data={"embeddings": [[1, 0], [0, 1]]}))
        out = Embedder("http://x/api/embed", post=post).encode(["a", "b"])
        self.assertEqual(len(out), 2)
        body = post.call_args.kwargs["json"]
        self.assertEqual((body["model"], body["input"], body["options"]), ("bge-m3", ["a", "b"], {"num_gpu": 0}))

    def test_missing_model_and_errors_are_silent_with_cooldown(self):
        for post, wait in ((mock.Mock(return_value=self.response(404)), 600), (mock.Mock(side_effect=OSError()), 60)):
            t = [1000.0]
            e = Embedder("u", post=post, clock=lambda: t[0])
            self.assertIsNone(e.encode(["a"]))
            self.assertIsNone(e.encode(["a"]))
            self.assertEqual(post.call_count, 1)        # her soruda yeniden denenmez
            t[0] += wait
            e.encode(["a"])
            self.assertEqual(post.call_count, 2)

    def test_vector_helpers(self):
        v = normalize([0.5, 0.25])
        self.assertEqual(unpack(pack(v)), v)
        self.assertAlmostEqual(cosine(v, v), 1.0, places=5)
        self.assertEqual(cosine(v, normalize([1.0])), 0.0)


class ExtractTest(Base):
    def test_waits_for_idle_then_runs_once(self):
        self.say("ESP32 ile kask yapıyorum", ago=30)
        k = self.keeper()
        self.assertEqual(k.tick(), "")
        self.now += timedelta(seconds=100)
        self.replies = [self.facts(("Kullanıcı ESP32 ile kask yapıyor.", "proje", 0))]
        self.assertEqual(k.tick(), "çıkarım")
        self.assertEqual(k.tick(), "")
        rec = self.mem.list_memories()[0]
        self.assertEqual((rec["kind"], rec["source"]), ("proje", "otomatik"))
        self.assertEqual(k.drain_learned(), ["Kullanıcı ESP32 ile kask yapıyor."])
        self.assertEqual(k.drain_learned(), [])

    def test_disabled(self):
        self.say("ESP32 ile kask yapıyorum")
        self.assertEqual(self.keeper(auto_extract=False).tick(), "")
        self.assertEqual(self.prompts, [])

    def test_updates_old_record_and_keeps_history(self):
        mid = self.mem.add_memory("Kullanıcının en sevdiği renk mavi")["id"]
        self.say("artık en sevdiğim renk yeşil")
        self.replies = [self.facts(("Kullanıcının en sevdiği renk yeşil", "tercih", mid))]
        self.keeper().tick()
        items = self.mem.list_memories()
        self.assertEqual([(m["id"], m["content"], m["source"]) for m in items],
                         [(mid, "Kullanıcının en sevdiği renk yeşil", "otomatik")])
        with self.mem._connect() as db:
            self.assertEqual(db.execute("SELECT content, source FROM memory_history").fetchall(),
                             [("Kullanıcının en sevdiği renk mavi", "elle")])

    def test_wrong_old_id_does_not_overwrite(self):
        mid = self.mem.add_memory("Kullanıcının köpeğinin adı Pamuk")["id"]
        self.say("Godot ile oyun yapıyorum")
        self.replies = [self.facts(("Kullanıcı Godot ile oyun geliştiriyor", "proje", mid))]
        self.keeper().tick()
        self.assertEqual(len(self.contents()), 2)

    def test_same_fact_is_not_duplicated_and_deleted_fact_stays_deleted(self):
        self.mem.add_memory("Kullanıcı kahve sever")
        gone = self.mem.add_memory("Kullanıcı satranç oynar")["id"]
        self.mem.delete_memory(gone)
        self.say("kahve severim, satranç oynarım")
        self.replies = [self.facts(("Kullanıcı kahve sever.", "tercih", 0), ("Kullanıcı satranç oynar.", "tercih", 0))]
        self.keeper().tick()
        self.assertEqual(self.contents(), ["Kullanıcı kahve sever"])

    def test_sensitive_is_neither_sent_nor_saved(self):
        self.say("wifi şifrem deniz1234")
        self.say("tansiyon ilacı kullanıyorum")
        self.say("Godot ile oyun yapıyorum")
        self.replies = [self.facts(("Kullanıcının maaşı 50000 TL", "genel", 0),
                                   ("Kullanıcı Godot kullanıyor", "proje", 0))]
        self.keeper().tick()
        self.assertNotIn("deniz1234", self.prompts[0])
        self.assertNotIn("tansiyon", self.prompts[0])
        self.assertEqual(self.contents(), ["Kullanıcı Godot kullanıyor"])

    def test_at_most_five(self):
        self.say("bir sürü şey anlattım")
        words = ("gitar", "satranç", "yüzme", "bisiklet", "resim", "fotoğraf", "kamp")
        self.replies = [self.facts(*[(f"Kullanıcı {w} ile ilgilenir", "tercih", 0) for w in words])]
        self.keeper().tick()
        self.assertEqual(len(self.contents()), 5)

    def test_task_sessions_and_old_messages_are_skipped(self):
        self.say("arka plan görevi", session="task-1", source="task")
        self.say("eski mesaj")
        self.assertEqual(self.keeper(start_id=2).tick(), "")
        self.assertEqual(self.prompts, [])

    def test_busy_error_and_bad_json(self):
        self.say("ESP32 ile kask yapıyorum")
        k = self.keeper()
        good = self.facts(("Kullanıcı kask yapıyor", "proje", 0))
        self.replies = [None, RuntimeError("Ollama kapalı"), good]
        self.assertEqual(k.tick(), "")                  # meşgul
        self.assertEqual(k.tick(), "")                  # hata -> bekleme süresi
        self.assertEqual(k.tick(), "")
        self.assertEqual(len(self.prompts), 2)
        self.now += timedelta(seconds=301)
        self.assertEqual(k.tick(), "çıkarım")           # mesaj kaybolmadı
        self.say("başka bir şey daha")
        self.replies = ["bozuk"] * 3
        self.assertEqual([k.tick(), k.tick(), k.tick(), k.tick()], ["", "", "çıkarım", ""])


class EventAndProfileTest(Base):
    def test_day_becomes_one_line(self):
        day = self.now - timedelta(days=1)
        for text in ("kaskı konuşalım", "motoru değiştirdim"):
            self.say(text, ago=86400)
        self.say("bugünkü mesaj")
        self.replies = [{"ozet": "Kask motoru değiştirildi."}]
        k = self.keeper(auto_extract=False, events=True)
        self.assertEqual(k.run_pending(), ["olay"])
        rec = self.mem.list_memories()[0]
        self.assertTrue(rec["content"].startswith(f"{day.day} "))
        self.assertIn(f"{day.year}: Kask motoru değiştirildi.", rec["content"])
        self.assertEqual((rec["kind"], rec["source"]), ("olay", "otomatik"))
        self.assertNotIn("bugünkü", self.prompts[0])
        self.now += timedelta(hours=1)
        if self.now.date() == (day + timedelta(days=1)).date():
            self.assertEqual(k.run_pending(), [])       # aynı gün ikinci kez özetlenmez

    def test_profile_weekly_and_after_changes(self):
        for c in ("Kullanıcı kask yapıyor", "Kullanıcı kahve sever", "Kullanıcının köpeği Pamuk", "Maaşım 50000 TL"):
            self.mem.save_memory(c)
        k = self.keeper(auto_extract=False, profile=True)
        self.replies = ["Kullanıcı kask yapıyor. Maaşı 50000 TL. " + "kelime " * 300]
        self.assertEqual(k.tick(), "profil")
        self.assertNotIn("50000", self.prompts[0])
        self.assertNotIn("50000", self.mem.profile())
        self.assertLessEqual(len(self.mem.profile().split()), 150)
        self.assertEqual(k.tick(), "")
        self.now += timedelta(days=8)
        self.replies = ["Yeni profil."]
        self.assertEqual(k.tick(), "profil")
        self.mem.forget_memory("Pamuk")                 # unutulan bilgi profilde kalmasın
        self.assertEqual(self.mem.profile(), "")

    def test_trim_words(self):
        self.assertEqual(trim_words("bir iki. üç dört beş", 3), "bir iki.")
        self.assertEqual(trim_words("kısa metin"), "kısa metin")


class SensitiveTest(unittest.TestCase):
    def test_caught(self):
        for t in ("Wi-Fi şifrem 1234", 'API_KEY = "abcdef"', "sk-ant-abc", "IBAN TR12 0006 1005", "12345678901",
                  "Şeker hastasıyım", "doktora gittim", "maaşım yattı", "kredi çektim", "bunu 500 TL'ye aldım",
                  "kart 4111 1111 1111 1111", "babamın ameliyatı",
                  "ilacımı aldım", "pin kodum 1234"):
            self.assertTrue(is_sensitive(t), t)

    def test_normal_text_passes(self):
        for t in ("Kullanıcı ESP32 ile kask yapıyor", "Yarın okuldan gelirken arayacak", "Kullanıcı kırmızı rengi sever",
                  "Kullanıcının kız kardeşi Ayşe", "2026 yılında Godot öğrendi", "Kiraz sever",
                  "vizör daha hızlı açılacak", "butona bastım", "ESP32 pin 5 LED"):
            self.assertFalse(is_sensitive(t), t)


class BrainTest(Base):
    def make(self):
        b = JarvisBrain.__new__(JarvisBrain)
        b.memory = self.mem
        b._ollama_slots = threading.Semaphore(1)
        return b

    def test_profile_leads_system_prompt(self):
        b = self.make()
        self.assertEqual(b._system_prompt(), brain_mod.SYSTEM_PROMPT)
        self.mem.set_profile("Kullanıcı kask yapıyor.")
        self.assertTrue(b._system_prompt().startswith("KULLANICI PROFİLİ"))
        self.assertIn(brain_mod.SYSTEM_PROMPT.strip(), b._system_prompt())

    def test_keeper_uses_only_local_model_and_never_waits(self):
        b = self.make()
        resp = mock.Mock()
        resp.json.return_value = {"message": {"content": "{}"}}
        with mock.patch.object(JarvisBrain, "_cloud", return_value="anthropic") as cloud, \
                mock.patch.object(brain_mod.requests, "post", return_value=resp) as post:
            self.assertEqual(b._keeper_ask("x", {"type": "object"}), "{}")
            cloud.assert_not_called()
            self.assertEqual(post.call_args.args[0], brain_mod.OLLAMA_URL)
            b._acquire_slot()
            self.assertIsNone(b._keeper_ask("x"))
            self.assertEqual(post.call_count, 1)

    def test_learner_uses_keeper(self):
        from core import knowledge as K
        from core import learner as L
        self.say("ESP32 ile kask yapıyorum")
        self.say("devam edelim")
        brain = mock.Mock()
        brain.memory = self.mem
        brain.keeper = self.keeper()
        self.replies = [self.facts(("Kullanıcı kask yapıyor", "proje", 0))]
        d = Path(self.tmp.name)
        view = K._LearnerView(K.KnowledgeBase(d / "kb", index_path=d / "idx.db"))
        with mock.patch.object(L, "data_path", lambda *p: d.joinpath(*p)), mock.patch.object(K, "_view", view):
            self.assertIn("1 yeni bilgi", L.LearningLoop(brain, research=False).run_once())
            self.assertIn("kask", (d / "kb" / "kullanici" / "jarvis_ogrendikleri.md").read_text("utf-8"))
        brain.plain_chat.assert_not_called()


try:
    from core import phone_server as ps
except ImportError:
    ps = None


@unittest.skipUnless(ps, "flask kurulu değil")
class PhoneCompatTest(Base):
    def test_optional_fields(self):
        H = {"X-Jarvis-Token": "tok"}
        with mock.patch.object(ps, "load_token", return_value="tok"):
            c = ps.PhoneServer(mock.Mock(memory=self.mem)).app.test_client()
        c.post("/api/memories", json={"content": "Eski istemci"}, headers=H)
        c.post("/api/memories", json={"items": [{"client_id": "c1", "content": "Yeni", "kind": "proje"},
                                                {"client_id": "c2", "content": "Bozuk tür", "kind": "xyz",
                                                 "source": "otomatik"}]}, headers=H)
        got = {m["content"]: (m["kind"], m["source"]) for m in c.get("/api/memories", headers=H).get_json()["memories"]}
        self.assertEqual(got, {"Eski istemci": ("genel", "elle"), "Yeni": ("proje", "elle"), "Bozuk tür": ("genel", "elle")})


if __name__ == "__main__":
    unittest.main()
