import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP_HOME = tempfile.mkdtemp(prefix="wrenhome-")
os.environ["WREN_HOME"] = TMP_HOME

from wren import config, credibility, hack, library, review, sources  # noqa: E402
from wren.agents import Ctx  # noqa: E402
from wren.brain import Brain, est_tokens, tokenize  # noqa: E402
from wren.llm import Offline, Provider  # noqa: E402
from wren.mascot_model import pose, render_shapes, scene, shade, svg  # noqa: E402
from wren.orchestrator import MiniGraph, run_research  # noqa: E402
from wren import report  # noqa: E402

ARXIV_XML = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2401.1</id>
<published>2024-01-02T00:00:00Z</published><title>Red light violation detection with YOLO</title>
<summary>We detect vehicles crossing on red.</summary></entry></feed>"""
OPENALEX = {"results": [{"display_name": "Traffic enforcement and compliance", "doi": "https://doi.org/x",
                         "publication_year": 2021, "cited_by_count": 340, "type": "article",
                         "primary_location": {"source": {"display_name": "Transport Policy"}},
                         "abstract_inverted_index": {"Cameras": [0], "reduce": [1], "violations": [2]}}]}
GITHUB = {"items": [{"full_name": "a/signal-violation", "html_url": "https://github.com/a/signal-violation",
                     "description": "detect red light jumping", "stargazers_count": 1200,
                     "pushed_at": time.strftime("%Y-%m-%dT00:00:00Z"), "archived": False,
                     "license": {"spdx_id": "MIT"}, "open_issues_count": 3},
                    {"full_name": "b/old", "html_url": "https://github.com/b/old", "description": "old",
                     "stargazers_count": 5, "pushed_at": "2015-01-01T00:00:00Z", "archived": True, "license": None}]}
HN = {"hits": [{"objectID": "1", "title": "Ask HN: why don't people follow traffic rules", "points": 120,
                "num_comments": 80, "created_at": "2023-05-01T00:00:00Z", "url": "https://x"}]}


def fake_fetch(url, **kw):
    if "arxiv" in url:
        return ARXIV_XML
    if "openalex" in url:
        return json.dumps(OPENALEX)
    if "github" in url:
        return json.dumps(GITHUB)
    if "algolia" in url:
        return json.dumps(HN)
    raise OSError("network down")


def grant_all():
    cfg = config.load()
    for p in config.PERMISSIONS:
        cfg["permissions"][p] = True
    cfg["provider"] = "offline"
    cfg["initialized"] = True
    config.save(cfg)
    return cfg


def make_project() -> Path:
    d = Path(tempfile.mkdtemp(prefix="proj-"))
    (d / ".git").mkdir()
    (d / "app").mkdir()
    (d / "app" / "auth.py").write_text(
        "import hashlib\n\n\ndef login_user(email, password):\n    \"\"\"Check the user's password.\"\"\"\n"
        "    return verify_password(email, password)\n\n\nclass SessionStore:\n    pass\n")
    (d / "web").mkdir()
    (d / "web" / "leaderboard.js").write_text(
        "export function renderLeaderboard(rows) {\n  const el = document.getElementById('lb');\n"
        "  el.textContent = rows.map(r => r.name).join(', ');\n}\n")
    (d / "README.md").write_text("# Pothole Patrol\nCitizens report potholes; the ward office fixes them.\n")
    (d / "node_modules").mkdir()
    (d / "node_modules" / "junk.js").write_text("function shouldNotIndex(){}")
    return d


class Config(unittest.TestCase):
    def test_clamp_and_set(self):
        self.assertEqual(config.clamp_size(10), 48)
        self.assertEqual(config.clamp_size(999), 160)
        self.assertEqual(config.clamp_size("x"), 96)
        cfg = config.set_value(config.load(), "mascot.size", "500")
        self.assertEqual(cfg["mascot"]["size"], 160)

    def test_import_whitelist(self):
        base = config.load()
        base["permissions"]["run_coderabbit"] = False
        cfg = config.import_site_config(base, {
            "mascot": {"character": "owl", "size": 20, "accent": "#123456", "corner": "top-left"},
            "provider": "rm -rf /", "specialists": ["traffic"] * 30, "permissions": {"run_coderabbit": True}})
        self.assertEqual(cfg["mascot"]["character"], "owl")
        self.assertEqual(cfg["mascot"]["size"], 48)
        self.assertNotEqual(cfg["provider"], "rm -rf /")
        self.assertEqual(len(cfg["pinned_specialists"]), 20)
        self.assertFalse(cfg["permissions"]["run_coderabbit"])  # site config can't grant permissions

    def test_permissions(self):
        cfg = config.load()
        cfg["permissions"]["web_research"] = False
        with self.assertRaises(config.PermissionDenied):
            config.require(cfg, "web_research")

    def test_no_key_saved(self):
        cfg = config.load()
        cfg["api_key"] = "sk-secret"
        config.save(cfg)
        self.assertNotIn("sk-secret", config.config_path().read_text())


class Library(unittest.TestCase):
    def test_counts_and_unique(self):
        ids = [p["id"] for p in library.playbooks()]
        self.assertGreaterEqual(len(ids), 200)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(library.realities()), 40)
        self.assertTrue(all(r["reality"] and r["design"] for r in library.realities()))

    def test_routing(self):
        r = library.route("reduce traffic signal violations with cctv", k=3)
        self.assertEqual(r[0]["id"], "traffic")
        ids = [x["id"] for x in library.relevant_realities("traffic signal app for drivers")]
        self.assertIn("rules-ignored", ids)
        self.assertIn("partial-adoption", ids)
        self.assertEqual(library.route("zzzz qqqq"), [])

    def test_pinned(self):
        r = library.route("zzzz", pinned=["pitch-story"])
        self.assertEqual([x["id"] for x in r], ["pitch-story"])


class Sources(unittest.TestCase):
    def test_parsers(self):
        self.assertEqual(sources.arxiv("x", fetch=fake_fetch)[0]["year"], 2024)
        oa = sources.openalex("x", fetch=fake_fetch)[0]
        self.assertEqual(oa["summary"], "Cameras reduce violations")
        self.assertTrue(oa["signals"]["peer_reviewed"])
        self.assertEqual(len(sources.github("x", fetch=fake_fetch)), 2)

    def test_dead_source_isolated(self):
        res, errs = sources.search_all("x", fetch=fake_fetch)
        self.assertGreaterEqual(len(res), 4)
        self.assertTrue(any("semantic_scholar" in e for e in errs))

    def test_credibility(self):
        ranked = credibility.rank(sources.github("x", fetch=fake_fetch) + sources.openalex("x", fetch=fake_fetch))
        by = {s["title"]: s for s in ranked}
        self.assertGreater(by["a/signal-violation"]["credibility"], by["b/old"]["credibility"])
        self.assertIn("archived — abandoned", by["b/old"]["caveats"])
        self.assertEqual(by["Traffic enforcement and compliance"]["tier"], "strong")


class BrainTests(unittest.TestCase):
    def setUp(self):
        grant_all()
        self.proj = make_project()
        self.b = Brain(self.proj)

    def tearDown(self):
        shutil.rmtree(self.proj, ignore_errors=True)

    def test_index_search_symbols(self):
        st = self.b.build()
        self.assertEqual(st["files"], 3)  # node_modules skipped
        self.assertEqual(self.b.find_symbol("login_user")[0]["line"], 4)
        self.assertEqual(self.b.find_symbol("renderLeaderboard")[0]["file"], "web/leaderboard.js")
        hits = self.b.search("where is the password login")
        self.assertEqual(hits[0]["file"], "app/auth.py")

    def test_incremental(self):
        self.b.build()
        st = Brain(self.proj).build()
        self.assertEqual(st["reused"], 3)

    def test_context_budget(self):
        (self.proj / "big.py").write_text("\n".join(f"def login_helper_{i}(): return 'login {i}'" for i in range(800)))
        ctx, refs = self.b.context("login", budget_tokens=300)
        self.assertLessEqual(est_tokens(ctx), 380)
        self.assertTrue(refs)

    def test_graphify(self):
        g = self.proj / "graphify-out"
        g.mkdir()
        (g / "GRAPH_REPORT.md").write_text("# God nodes\n- login_user")
        (g / "graph.json").write_text(json.dumps({"nodes": [
            {"id": "n1", "label": "login_user", "source_file": "app/auth.py", "source_location": 4},
            {"id": "n2", "label": "SessionStore", "source_file": "app/auth.py"}],
            "links": [{"source": "n1", "target": "n2", "relation": "uses", "confidence": "EXTRACTED"}]}))
        ctx, _ = self.b.context("login_user session", 1500)
        self.assertIn("login_user —uses→ SessionStore", ctx)
        self.assertIn("God nodes", ctx)

    def test_remember(self):
        self.b.remember("Judges at this event care about offline mode", "judging note")
        hits = Brain(self.proj).search("what do judges care about offline")
        self.assertEqual(hits[0]["kind"], "note")

    def test_partial_symbol_match(self):
        ctx, refs = self.b.context("where is the user login handled", 1500)
        self.assertIn("login_user → app/auth.py:4", ctx)
        self.assertEqual(set(self.b.summary()["languages"]), {".py", ".js"})

    def test_tokenize_camel(self):
        self.assertIn("leaderboard", tokenize("renderLeaderboard"))


class FakeLLM(Provider):
    """Scores low the first time, high the second time, to exercise the judge loop."""
    name = "fake"

    def __init__(self):
        self.judge_calls = 0
        self.prompts = []

    def complete(self, prompt, system=""):
        self.prompts.append(prompt)
        if "Score 1-10" in prompt:
            self.judge_calls += 1
            v = 5 if self.judge_calls == 1 else 8
            return "\n".join(f"{k}: {v}" for k in ("innovation", "impact", "feasibility", "technical",
                                                   "real_world_survival", "story")) + "\nWEAKEST: story is generic"
        if "SEARCH:" in prompt:
            return "Riders and police both lose.\nSEARCH: red light violation; traffic enforcement india"
        return "ok: " + prompt[:40]


class Orchestration(unittest.TestCase):
    def setUp(self):
        self.cfg = grant_all()
        self.proj = make_project()
        os.chdir(self.proj)

    def tearDown(self):
        os.chdir(ROOT)
        shutil.rmtree(self.proj, ignore_errors=True)

    def test_minigraph_loop(self):
        g = MiniGraph()
        g.add_node("a", lambda s: {"n": s.get("n", 0) + 1})
        g.set_entry_point("a")
        g.add_conditional_edges("a", lambda s: "again" if s["n"] < 3 else "stop", {"again": "a", "stop": "__end__"})
        self.assertEqual(g.compile().invoke({})["n"], 3)

    def test_offline_research_report(self):
        st = run_research("Reduce traffic signal violations in Bengaluru", Ctx(Offline(), self.cfg, fetch=fake_fetch), 24, 3)
        self.assertEqual(st["engine"] in ("builtin", "langgraph"), True)
        self.assertIn("rules-ignored", st["realities"])
        self.assertIn("authority", st["novelty"])
        self.assertTrue(st["sources"])
        md = report.render(st)
        for h in ("Judge scorecard", "real world", "Build plan", "Pitch", "Sources and why they hold up"):
            self.assertIn(h, md)
        p = report.save(st, self.proj)
        self.assertTrue(p.exists())

    def test_ai_research_loops_once(self):
        llm = FakeLLM()
        st = run_research("traffic violations", Ctx(llm, self.cfg, fetch=fake_fetch), 24, 4, prefer="builtin")
        self.assertEqual(llm.judge_calls, 2)
        self.assertEqual(st["loops"], 1)
        self.assertEqual(st["score_avg"], 8.0)
        self.assertEqual(st["queries"], ["red light violation", "traffic enforcement india"])
        novelty_prompts = [p for p in llm.prompts if "Propose 3 distinct angles" in p]
        self.assertIn("story is generic", novelty_prompts[-1])  # judge feedback fed back

    def test_brain_failure_falls_back_once(self):
        from wren.llm import LLMError

        class Broken(Provider):
            name = "broken"
            calls = 0

            def complete(self, prompt, system=""):
                Broken.calls += 1
                raise LLMError("not logged in")

        st = run_research("pothole reporting", Ctx(Broken(), self.cfg, fetch=fake_fetch), prefer="builtin")
        self.assertEqual(Broken.calls, 1)
        self.assertEqual(st["loops"], 0)
        self.assertEqual(st["errors"], ["not logged in"])

    def test_web_permission_respected(self):
        cfg = dict(self.cfg, permissions={**self.cfg["permissions"], "web_research": False})
        st = run_research("x y z", Ctx(Offline(), cfg, fetch=fake_fetch))
        self.assertEqual(st["sources"], [])


class PromptReviewHack(unittest.TestCase):
    def setUp(self):
        self.cfg = grant_all()
        self.proj = make_project()

    def tearDown(self):
        shutil.rmtree(self.proj, ignore_errors=True)

    def test_prompt_pro(self):
        from wren.promptpro import enhance
        r = enhance("add rate limiting to login_user", Brain(self.proj), Ctx(Offline(), self.cfg))
        self.assertIn("app/auth.py", r["prompt"])
        self.assertIn("## Acceptance criteria", r["prompt"])

    def test_review(self):
        (self.proj / "app" / "cfg.py").write_text(
            'AWS = "AKIA' + "ABCDEFGHIJKLMNOP" + '"\nimport subprocess\nsubprocess.run(cmd, shell=True)\n'
            'x = "AKIA' + 'ABCDEFGHIJKLMNOQ"  # wren:ignore\n')
        (self.proj / ".env").write_text("KEY=1")
        f = review.builtin_scan(self.proj)
        titles = [x["title"] for x in f]
        self.assertIn("AWS access key", titles)
        self.assertIn("Shell command with shell=True", titles)
        self.assertIn(".env exists but is not in .gitignore", titles)
        self.assertEqual(sum(1 for x in f if x["title"] == "AWS access key"), 1)
        self.assertEqual(f[0]["severity"], "critical")

    def test_wren_source_is_clean(self):
        self.assertEqual([x for x in review.builtin_scan(ROOT) if x["severity"] in ("critical", "high")], [])

    def test_hack_clock(self):
        hack.start(24, "mobility", self.proj, now=1000.0)
        s = hack.status(self.proj, now=1000.0 + 3 * 3600)
        self.assertEqual(s["left"], "21h 00m")
        self.assertIn("Core demo path", s["milestone"])
        self.assertTrue(hack.status(self.proj, now=1000.0 + 25 * 3600)["over"])
        self.assertTrue(hack.stop(self.proj))


class Mascot(unittest.TestCase):
    def test_render_and_blink(self):
        def eye_height(t):
            items = scene("wren", "#F2A541", pose(t))
            eye = items[14]["points"]  # the eye circle (shape order from mascots.json)
            ys = eye[1::2]
            return max(ys) - min(ys)
        self.assertLess(eye_height(4.3 * 3 + 0.08), eye_height(1.0) * 0.3)
        big = render_shapes("owl", "#F2A541", 160, pose(0))
        self.assertTrue(all(-5 <= v <= 170 for s in big for v in s.get("points", [])))

    def test_svg_and_shade(self):
        for n in ("wren", "owl", "cat", "unknown"):
            ET.fromstring(svg(n))
        self.assertEqual(shade("#ffffff", 0.5), "#7f7f7f")


class MoodTests(unittest.TestCase):
    def test_moods(self):
        from wren.mascot_model import Mood
        m = Mood(sleep_after=10)
        self.assertEqual(m.update(0, pointer=(0, 0))[0], "idle")
        self.assertEqual(m.update(1, busy=True, pointer=(0, 0))[0], "working")
        self.assertEqual(m.update(2, events=[{"t": 1.5, "kind": "done"}], pointer=(0, 0))[0], "happy")
        self.assertEqual(m.update(6, events=[{"t": 1.5, "kind": "done"}], pointer=(0, 0))[0], "idle")  # same event: no re-trigger
        self.assertEqual(m.update(13, pointer=(0, 0))[0], "sleep")
        st, look = m.update(14, pointer=(400, 0), center=(0, 0))
        self.assertEqual((st, look[0]), ("idle", 1.0))  # wakes up and looks right
        self.assertEqual(m.update(15, hack={"milestone": "a", "left_seconds": 9000}, pointer=(400, 0))[0], "idle")
        self.assertEqual(m.update(16, hack={"milestone": "b", "left_seconds": 9000}, pointer=(400, 0))[0], "happy")
        self.assertEqual(m.update(30, hack={"milestone": "b", "left_seconds": 1200}, pointer=(1, 1))[0], "alert")

    def test_every_state_renders(self):
        from wren.mascot_model import STATES, animated_svg, badge_svg, smooth_closed_path
        for ch in ("wren", "owl", "cat"):
            for st in STATES:
                for t in (0.0, 0.2, 1.7, 4.2):
                    items = render_shapes(ch, "#F2A541", 120, pose(t, st, (0.5, -0.5)))
                    self.assertTrue(all(len(i.get("points", [0, 0])) % 2 == 0 for i in items))
            ET.fromstring(animated_svg(ch))
            ET.fromstring(badge_svg(ch))
        # Tk-compatible smoothing: path starts at the midpoint of the first two control points
        self.assertTrue(smooth_closed_path([0, 0, 10, 0, 10, 10]).startswith("M5,0Q10,0"))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_js_python_parity(self):
        """The website's JS animation must draw exactly what the desktop mascot draws."""
        import re
        from wren.mascot_model import STATES, svg_items
        cases = [[n, st, t, lx, ly] for n in ("wren", "owl", "cat") for st in STATES
                 for t, lx, ly in ((0.0, 0, 0), (1.37, 0.6, -0.4), (4.31, -1, 1), (9.9, 0.2, 0.2))]
        out = subprocess.run(["node", str(ROOT / "tests" / "mascot_parity.js"), json.dumps(cases)],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        js = json.loads(out.stdout)
        num = re.compile(r"-?\d+(?:\.\d+)?")
        for c, j in zip(cases, js):
            py = svg_items(scene(c[0], "#F2A541", pose(c[2], c[1], (c[3], c[4]))))
            self.assertEqual(num.sub("#", py), num.sub("#", j), c)  # same structure
            for a, b in zip(num.findall(py), num.findall(j)):
                self.assertAlmostEqual(float(a), float(b), delta=0.011, msg=c)

    @unittest.skipUnless(__import__("importlib").util.find_spec("tkinter") and
                         (os.name == "nt" or __import__("sys").platform == "darwin" or os.environ.get("DISPLAY")),
                         "needs Tk and a display")
    def test_real_mascot_window(self):
        grant_all()
        from wren import mascot

        class FakeClient:
            base, token = "http://127.0.0.1:1", "x"

            def call(self, method, path, body=None, timeout=5):
                return {"hack": {"left": "1h 00m", "left_seconds": 3000, "milestone": "m"}, "events": []}

        mascot.run(quit_after_ms=2500, client=FakeClient())
        import gc
        gc.collect()


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        grant_all()
        cls.proj = make_project()
        from wren.server import serve
        cls.srv = serve(cls.proj, port=0, quiet=True)
        cls.port = cls.srv.server_address[1]
        cls.token = config.token()
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        shutil.rmtree(cls.proj, ignore_errors=True)

    def req(self, method, path, body=None, token=True):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                   data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Content-Type": "application/json",
                                            **({"X-Wren-Token": self.token} if token else {})})
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw and resp.headers.get_content_type() == "application/json" else raw)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_boards_routes(self):
        st, r = self.req("POST", "/board/save", {"me": "Asha", "name": "Arch", "data": {"nodes": [{"id": "a", "t": "rect", "x": 0, "y": 0, "w": 9, "h": 9}], "edges": []}})
        self.assertEqual(st, 200)
        bid = r["board"]["id"]
        self.assertEqual(self.req("GET", "/boards")[1]["boards"][0]["id"], bid)
        self.assertEqual(self.req("GET", f"/board?id={bid}")[1]["board"]["data"]["nodes"][0]["t"], "rect")
        self.assertEqual(self.req("POST", "/board/save", {"me": "Asha", "id": bid, "name": "Arch", "data": {}, "version": 7})[0], 409)
        self.assertEqual(self.req("GET", "/boards", token=False)[0], 401)
        self.assertEqual(self.req("POST", "/board/delete", {"me": "Asha", "id": bid})[0], 200)

    def test_auth(self):
        self.assertEqual(self.req("GET", "/health", token=False)[0], 200)
        self.assertEqual(self.req("POST", "/ask", {"question": "x"}, token=False)[0], 401)

    def test_dns_rebinding_blocked(self):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/health", headers={"Host": "evil.example.com"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(r, timeout=5)
        self.assertEqual(e.exception.code, 403)

    def test_ask_offline_refs(self):
        code, r = self.req("POST", "/ask", {"question": "where is login_user"})
        self.assertEqual(code, 200)
        self.assertEqual(r["refs"][0]["file"], "app/auth.py")
        self.assertEqual(r["brain"], "offline")

    def test_reveal_roundtrip(self):
        while self.req("GET", "/reveal/next?wait=0.1")[0] == 200:  # drain earlier reveals
            pass
        self.req("POST", "/reveal", {"file": "app/auth.py", "line": 4, "note": "here"})
        code, item = self.req("GET", "/reveal/next?wait=2")
        self.assertEqual((code, item["line"]), (200, 4))
        self.assertEqual(self.req("GET", "/reveal/next?wait=0.2")[0], 204)

    def test_research_job(self):
        from wren import sources as s
        orig = s.Fetch
        s.Fetch = fake_fetch
        try:
            code, r = self.req("POST", "/research", {"topic": "pothole reporting", "hours": 12})
            self.assertEqual(code, 202)
            for _ in range(100):
                _, j = self.req("GET", f"/jobs/{r['job']}")
                if j["status"] != "running":
                    break
                time.sleep(0.1)
            self.assertEqual(j["status"], "done", j.get("error"))
            self.assertTrue(Path(j["report"]).exists())
        finally:
            s.Fetch = orig

    def test_propose_safety(self):
        code, _ = self.req("POST", "/propose", {"file": "../../etc/passwd", "new_text": "x"})
        self.assertEqual(code, 400)
        code, meta = self.req("POST", "/propose", {"file": "app/auth.py", "new_text": "# new", "reason": "tidy"})
        self.assertEqual(code, 200)
        self.assertEqual((self.proj / "app" / "auth.py").read_text().startswith("import hashlib"), True)  # untouched

    def test_permission_403(self):
        eng = self.srv.engine
        eng.cfg["permissions"]["read_project"] = False
        eng.brains.clear()
        try:
            code, r = self.req("POST", "/ask", {"question": "x"})
            self.assertEqual((code, r["permission"]), (403, "read_project"))
        finally:
            eng.cfg["permissions"]["read_project"] = True

    def test_mood_endpoint(self):
        code, _ = self.req("POST", "/mood", {"state": "happy", "seconds": 3})
        self.assertEqual(code, 200)
        self.assertEqual(self.req("POST", "/mood", {"state": "evil"})[0], 400)
        _, s = self.req("GET", "/status")
        self.assertTrue(any(e["kind"] == "mood" and e["msg"].startswith("happy:") for e in s["events"]))

    def test_hud_and_status(self):
        code, html = self.req("GET", f"/hud?token={self.token}")
        self.assertEqual(code, 200)
        self.assertIn(self.token.encode(), html)
        code, s = self.req("GET", "/status")
        self.assertEqual(s["project"]["name"], self.proj.name)


    def test_app_files_public_api_private(self):
        code, html = self.req("GET", "/app/", token=False)
        self.assertEqual(code, 200)
        self.assertIn(b"app.js", html)
        for f in ("app.js", "store.js", "app.css", "manifest.webmanifest", "sw.js", "icon-192.png", "mishti.js"):
            self.assertEqual(self.req("GET", f"/app/{f}", token=False)[0], 200, f)
        self.assertNotIn(self.token.encode(), html)  # the key never ships inside the page
        for bad in ("/app/../server.py", "/app/..%2f..%2fserver.py", "/app/fonts/../../hud.html", "/app/nope.js"):
            self.assertEqual(self.req("GET", bad, token=False)[0], 404, bad)
        self.assertEqual(self.req("GET", "/team/board", token=False)[0], 401)

    def test_app_team_endpoints(self):
        from wren import team
        team.init("Citizens report potholes", "Asha:frontend,Ravi:backend", path=self.proj)
        code, plan = self.req("GET", "/team/plan")
        self.assertEqual(code, 200)
        self.assertEqual([m["name"] for m in plan["members"]], ["Asha", "Ravi"])
        self.assertEqual(self.req("POST", "/team/post", {"text": "hello team", "channel": "frontend", "me": "Asha"})[0], 200)
        self.assertEqual(self.req("POST", "/team/post", {"text": "   ", "me": "Asha"})[0], 400)
        self.assertEqual(self.req("POST", "/team/move", {"task_id": "fe-1", "status": "claim", "me": "Asha"})[0], 200)
        code, act = self.req("GET", "/team/activity?channel=frontend")
        self.assertEqual(act["events"][-1]["detail"], "hello team")
        code, docs = self.req("GET", "/team/docs")
        paths = {d["path"] for d in docs["docs"]}
        self.assertIn("TEAM.md", paths)
        self.assertIn(".wren-team/tasks/asha.md", paths)
        code, d = self.req("GET", "/team/doc?path=TEAM.md")
        self.assertIn("Citizens report potholes", d["text"])
        for bad in ("../../etc/passwd", "wren/config.py", ".wren-team/plan.json"):  # only listed markdown is readable
            self.assertEqual(self.req("GET", f"/team/doc?path={bad}")[0], 404, bad)

    def test_lan_host_allowlist(self):
        from wren.server import serve
        srv = serve(self.proj, port=0, quiet=True, allowed_hosts=["192.168.1.20"])
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_address[1]
            def get(host):
                r = urllib.request.Request(f"http://127.0.0.1:{port}/team/board", headers={"Host": f"{host}:{port}", "X-Wren-Token": self.token})
                try:
                    return urllib.request.urlopen(r, timeout=10).status
                except urllib.error.HTTPError as e:
                    return e.code
            self.assertEqual(get("192.168.1.20"), 200)
            self.assertEqual(get("attacker.example"), 403)
        finally:
            srv.shutdown()


class GroupTests(unittest.TestCase):
    """WhatsApp-style groups: leader, admins, invites, approvals, leaving, removal, and keys that stop working."""
    def setUp(self):
        grant_all()
        from wren import group
        self.g = group
        self.d = Path(tempfile.mkdtemp())
        group.create(self.d, "Sahay", "Nikhil", "Ongoing app for the RAS club", kind="project", deadline="2027-03-15", area="backend")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def join(self, name):
        code = self.g.invite(self.d, "Nikhil")
        return self.g.join(self.d, code, name)

    def test_create_and_project_clock(self):
        g = self.g.load(self.d)
        self.assertEqual((g["kind"], g["deadline"], self.g.leader(g)), ("project", "2027-03-15", "Nikhil"))
        self.assertEqual(self.g.clock(g)["unit"], "days")
        self.assertEqual(team.load(self.d)["members"][0]["name"], "Nikhil")  # blank board ready for leader tasks
        with self.assertRaises(self.g.GroupError):
            self.g.create(self.d, "Again", "Malay")

    def test_invite_join_and_keys(self):
        r = self.join("Malay")
        self.assertFalse(r["pending"])
        self.assertEqual(self.g.who(self.d, r["key"]), "Malay")
        self.assertIsNone(self.g.who(self.d, "wm_forged"))
        with self.assertRaises(self.g.GroupError):  # one device per name
            self.join("malay")
        self.assertEqual(self.g.rank(self.g.load(self.d), "Malay"), "member")
        old = self.g.invite(self.d, "Nikhil")
        new = self.g.invite(self.d, "Nikhil", "reset")
        self.assertNotEqual(old, new)
        with self.assertRaises(self.g.GroupError):
            self.g.join(self.d, old, "Kushal")
        with self.assertRaises(self.g.GroupError):  # members can't hand out invites unless the rule allows it
            self.g.invite(self.d, "Malay")
        self.g.set_rules(self.d, "Nikhil", add_members="all")
        self.assertTrue(self.g.invite(self.d, "Malay"))

    def test_approval_flow(self):
        self.g.set_rules(self.d, "Nikhil", approve_joins="on")
        r = self.join("Farhan")
        self.assertTrue(r["pending"])
        self.assertEqual(self.g.join_status(self.d, r["request"], r["secret"])["status"], "pending")
        self.assertIsNone(self.g.member(self.g.load(self.d), "Farhan"))
        self.assertEqual([q["name"] for q in self.g.requests(self.d, "Nikhil")], ["Farhan"])
        self.g.decide(self.d, "Nikhil", r["request"], True)
        st = self.g.join_status(self.d, r["request"], r["secret"])
        self.assertEqual(self.g.who(self.d, st["key"]), "Farhan")
        self.assertNotIn("key", self.g.join_status(self.d, r["request"], r["secret"]))  # handed over once
        with self.assertRaises(self.g.GroupError):
            self.g.join_status(self.d, r["request"], "wrong")

    def test_leadership_admins_and_removal(self):
        k_malay = self.join("Malay")["key"]
        self.join("Farhan")
        self.join("Kushal")
        G = self.g
        with self.assertRaises(G.GroupError):
            G.make_admin(self.d, "Malay", "Farhan")  # members can't promote
        G.make_admin(self.d, "Nikhil", "Malay")
        G.make_admin(self.d, "Malay", "Farhan")  # admins can
        with self.assertRaises(G.GroupError):
            G.make_admin(self.d, "Malay", "Farhan", make=False)  # only the leader dismisses admins
        with self.assertRaises(G.GroupError):
            G.remove(self.d, "Malay", "Farhan")  # admins can't remove admins
        with self.assertRaises(G.GroupError):
            G.remove(self.d, "Malay", "Nikhil")  # nobody removes the leader
        G.remove(self.d, "Malay", "Kushal")
        self.assertIsNone(G.member(G.load(self.d), "Kushal"))
        G.transfer(self.d, "Nikhil", "Malay")
        g = G.load(self.d)
        self.assertEqual((G.leader(g), G.rank(g, "Nikhil")), ("Malay", "admin"))
        with self.assertRaises(G.GroupError):
            G.transfer(self.d, "Nikhil", "Farhan")  # not the leader any more
        G.remove(self.d, "Malay", "Nikhil")
        self.assertEqual(G.who(self.d, k_malay), "Malay")

    def test_leader_leaves_successor(self):
        self.join("Malay")
        self.join("Farhan")
        self.g.make_admin(self.d, "Nikhil", "Farhan")
        self.g.leave(self.d, "Nikhil")  # longest-standing admin takes over, like WhatsApp
        g = self.g.load(self.d)
        self.assertEqual(self.g.leader(g), "Farhan")
        self.assertIsNone(self.g.member(g, "Nikhil"))
        self.g.leave(self.d, "Farhan", new_leader="Malay")
        self.assertEqual(self.g.leader(self.g.load(self.d)), "Malay")
        with self.assertRaises(self.g.GroupError):
            self.g.leave(self.d, "Malay")  # last one can't leave an empty group

    def test_tasks_released_when_member_leaves(self):
        self.join("Malay")
        t = team.add_task(self.d, "Nikhil", "Write the onboarding screens", owner="Malay", due="Fri")
        team.claim_task("Malay", t["task"]["id"], path=self.d)
        self.g.leave(self.d, "Malay")
        self.assertEqual(team.task_state(team._find(team.load(self.d), t["task"]["id"])[1]), "todo")
        ev = [e for e in team.activity(self.d) if e["verb"] == "group"]
        self.assertIn("left", ev[-1]["detail"])

    def test_rules_and_info(self):
        self.join("Malay")
        with self.assertRaises(self.g.GroupError):
            self.g.update_info(self.d, "Malay", name="Hijacked")
        with self.assertRaises(self.g.GroupError):
            self.g.set_rules(self.d, "Malay", edit_info="all")
        self.g.set_rules(self.d, "Nikhil", edit_info="all", send_general="admins")
        self.g.update_info(self.d, "Malay", description="Club app, v2")
        g = self.g.load(self.d)
        self.assertEqual(g["description"], "Club app, v2")
        self.assertFalse(self.g.can(g, "Malay", "send_general"))
        with self.assertRaises(self.g.GroupError):
            self.g.set_rules(self.d, "Nikhil", ask_wren="maybe")


class GroupServer(unittest.TestCase):
    """The same rules through the HTTP API, with each person's own key."""
    @classmethod
    def setUpClass(cls):
        grant_all()
        from wren import group
        from wren.server import serve
        cls.g = group
        cls.proj = make_project()
        group.create(cls.proj, "Sahay", "Nikhil", kind="project")
        cls.srv = serve(cls.proj, port=0, quiet=True)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.master = config.token()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        shutil.rmtree(cls.proj, ignore_errors=True)

    def call(self, method, path, body=None, key=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                   data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Content-Type": "application/json", **({"X-Wren-Token": key} if key else {})})
        try:
            with urllib.request.urlopen(r, timeout=20) as resp:
                return resp.status, json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_member_key_flow(self):
        code = self.g.invite(self.proj, "Nikhil")
        self.assertEqual(self.call("GET", "/group/preview?code=nope")[0], 403)
        st, pv = self.call("GET", f"/group/preview?code={code}")
        self.assertEqual(pv["name"], "Sahay")
        st, j = self.call("POST", "/group/join", {"code": code, "name": "Malay"})
        key = j["key"]
        st, me = self.call("GET", "/group", key=key)
        self.assertEqual((me["group"]["me"], me["group"]["my_rank"]), ("Malay", "member"))
        self.assertNotIn("invite", me["group"])  # members don't see the invite code by default
        # the body can't make you someone else
        st, t = self.call("POST", "/team/task", {"text": "Logo", "me": "Nikhil"}, key=key)
        self.assertEqual((st, t["owner"]), (200, "Malay"))
        self.assertEqual(self.call("POST", "/group/admin", {"name": "Malay"}, key=key)[0], 403)
        for path in ("/review", "/reveal", "/propose", "/group/create"):
            self.assertEqual(self.call("POST", path, {}, key=key)[0], 403, path)
        self.assertEqual(self.call("GET", "/connect", key=key)[0], 403)
        self.assertEqual(self.call("GET", "/hud", key=key)[0], 403)
        # announcement-only #general
        self.call("POST", "/group/rules", {"send_general": "admins", "me": "Nikhil"}, key=self.master)
        st, e = self.call("POST", "/team/post", {"text": "hi"}, key=key)
        self.assertEqual((st, e["error"]), (403, "Only admins can send messages in #general."))
        self.assertEqual(self.call("POST", "/team/post", {"text": "hi", "channel": "design"}, key=key)[0], 200)
        # removed: the key stops working immediately
        self.assertEqual(self.call("POST", "/group/remove", {"name": "Malay", "me": "Nikhil"}, key=self.master)[0], 200)
        self.assertEqual(self.call("GET", "/team/board", key=key)[0], 401)

    def test_connect_gives_invite_not_master_key(self):
        st, c = self.call("GET", "/connect", key=self.master)
        self.assertEqual(st, 200)
        self.assertNotIn(self.master, json.dumps(c))


class MCPTests(unittest.TestCase):
    def test_stdio_session(self):
        grant_all()
        proj = make_project()
        try:
            msgs = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "wren_find", "arguments": {"name": "login_user"}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "wren_context", "arguments": {"question": "where is the user login", "budget_tokens": 600}}},
                {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "wren_reality", "arguments": {"topic": "traffic violation app"}}},
                {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 7, "method": "bogus"},
            ]
            env = dict(os.environ, PYTHONPATH=str(ROOT))
            r = subprocess.run([sys.executable, "-m", "wren", "-C", str(proj), "mcp"], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                               capture_output=True, text=True, timeout=60, env=env)
            out = {o["id"]: o for o in map(json.loads, r.stdout.splitlines())}
            self.assertEqual(set(out), {1, 2, 3, 4, 5, 6, 7})  # no reply to the notification
            self.assertEqual(out[1]["result"]["serverInfo"]["name"], "wren")
            self.assertGreaterEqual(len(out[2]["result"]["tools"]), 9)
            self.assertIn("app/auth.py:4", out[3]["result"]["content"][0]["text"])
            self.assertIn("app/auth.py", out[4]["result"]["content"][0]["text"])
            self.assertIn("rules-ignored", out[5]["result"]["content"][0]["text"])
            self.assertEqual(out[6]["error"]["code"], -32602)
            self.assertEqual(out[7]["error"]["code"], -32601)
        finally:
            shutil.rmtree(proj, ignore_errors=True)


class ByteTests(unittest.TestCase):
    """Mishti the pixel cat: sprites, brain, CLI hooks."""

    def test_sprite_sheet_in_sync(self):
        from wren import pixelcat
        tmp = Path(tempfile.mkdtemp())
        meta = pixelcat.build(tmp)
        self.assertEqual(pixelcat.png_pixels((tmp / "sheet.png").read_bytes()),
                         pixelcat.png_pixels((ROOT / "wren" / "data" / "cat" / "sheet.png").read_bytes()),
                         "run: python -m wren.pixelcat")
        for a in ("sit", "walk", "run", "sleep", "groom", "dangle", "happy", "sad", "alert", "work", "bat", "fx_heart", "fx_yarn"):
            self.assertIn(a, meta["animations"])
        ET.fromstring(pixelcat.logo_svg())
        ET.fromstring(pixelcat.favicon_svg())

    def test_brain_wanders_perches_and_falls(self):
        from wren.pet import Ledge, Pet
        scr, floor, win = (0, 0, 1920, 1040), Ledge(0, 1920, 1040), Ledge(400, 1200, 300, "window")
        p = Pet(x=900, y=200, seed=7)
        seen, on_window = set(), False
        for i in range(9000):
            p.step(0.02, [floor, win] if i < 6000 else [floor], scr, pointer=(5, 5))
            seen.add(p.state)
            on_window |= p.ledge is win
            self.assertTrue(0 <= p.x <= 1920 and p.y <= 1041)
            p.frame()
        self.assertTrue(on_window)
        self.assertEqual(p.ledge.kind, "floor")
        self.assertTrue({"walk", "sit", "land"} <= seen)

    def test_drag_throw_pet_play(self):
        from wren.pet import Ledge, Pet
        scr, floor, win = (0, 0, 1920, 1040), Ledge(0, 1920, 1040), Ledge(400, 1200, 300, "window")
        p = Pet(x=500, y=1040, seed=3)
        p.ledge = floor
        p.grab(500, 990)
        self.assertEqual(p.frame()[0], "dangle")
        for k in range(6):
            p.drag(500 + 40 * k, 900 - 30 * k, k * 0.016)
        p.release()
        self.assertGreater(p.vx, 0)
        for _ in range(500):
            p.step(0.02, [floor], scr)
        self.assertEqual(p.y, 1040)
        p.set("sit", 5)
        for k in range(30):
            p.hover(p.x + (15 if k % 2 else -15), p.y - 40, k * 0.03)
        self.assertGreaterEqual(p.hearts, 1)
        self.assertTrue(any(f[0] == "heart" for f in p.fx))
        p.set_play("yarn", scr)
        p.toy.x, p.toy.y, p.toy.vx, p.toy.vy = 900, 300, 0, 0
        reached = False
        for _ in range(400):
            p.step(0.02, [floor, win], scr)
            reached |= p.ledge is win
        self.assertTrue(reached, "Mishti should leap up after a toy on a window")

    def test_moods_drive_byte(self):
        from wren.pet import Ledge, Pet
        scr, floor = (0, 0, 1000, 800), Ledge(0, 1000, 800)
        for mood, state in (("working", "work"), ("happy", "happy"), ("sad", "sad"), ("alert", "alert"), ("sleep", "sleep")):
            p = Pet(x=400, y=800, seed=1)
            p.ledge = floor
            p.set("sit", 3)
            p.step(0.02, [floor], scr, mood=mood)
            self.assertEqual(p.state, state, mood)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_web_byte_smoke(self):
        r = subprocess.run(["node", str(ROOT / "tests" / "pet_smoke.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_pitch_timer(self):
        import io
        from wren.pitch import plan, rehearse
        self.assertEqual([round(s) for _, s in plan(3)], [36, 90, 36, 18])
        t, moods = [0.0], []
        r = rehearse(1, ["a"], clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s), out=io.StringIO(),
                     on_mood=lambda m, secs: moods.append(m), tick=1)
        self.assertEqual((len(r["sections"]), moods), (4, ["alert", "happy"]))

    def test_scout_ranking(self):
        from wren import scout
        data = {"hackathons": [
            {"title": "Smart Mobility Hack", "url": "u1", "themes": [{"name": "IoT"}, {"name": "Social Good"}],
             "displayed_location": {"location": "Online"}, "time_left_to_submission": "12 days left",
             "registrations_count": 210, "prize_amount": "$<span>5,000</span>", "submission_period_dates": "Dec 1 - 20"},
            {"title": "Crypto Trading Bonanza", "url": "u2", "themes": [{"name": "Blockchain"}],
             "displayed_location": {"location": "New York"}, "time_left_to_submission": "1 day left", "registrations_count": 5000}]}
        got = scout.rank(scout.fetch("", fetch=lambda url, **kw: json.dumps(data)), ["iot", "python"])
        self.assertEqual(got[0]["title"], "Smart Mobility Hack")
        self.assertIn("online", got[0]["why"])
        self.assertTrue(any("prizes $5,000" in w for w in got[0]["why"]))

    @unittest.skipUnless(__import__("importlib").util.find_spec("tkinter") and
                         (os.name == "nt" or sys.platform == "darwin" or os.environ.get("DISPLAY")),
                         "needs Tk and a display")
    def test_real_desktop_pet(self):
        """Opens Mishti for real, drags/throws it, pets it, plays, and checks no Tk callback errored."""
        grant_all()
        from wren import desktop_pet

        class FakeClient:
            base, token = "http://127.0.0.1:1", "x"

            def call(self, method, path, body=None, timeout=5):
                return {"hack": {"left": "0h 40m", "left_seconds": 2400, "milestone": "m"},
                        "events": [{"t": __import__("time").time(), "kind": "mood", "msg": "happy:2"}]}

        steps = {"n": 0}

        def script(pet, now, ledges, area):
            steps["n"] += 1
            n = steps["n"]
            if n == 20:
                pet.grab(pet.x, pet.y - 60)
            elif 20 < n < 30:
                pet.drag(pet.x + 15, pet.y - 80, now)
            elif n == 30:
                pet.release()
            elif n == 60:
                pet.set_play("yarn", area)
            elif n == 90:
                pet.set_play("laser", area)
            elif n == 110:
                pet.hearts += 1

        res = desktop_pet.run(quit_after_ms=4000, client=FakeClient(), script=script)
        import gc
        gc.collect()  # finalise Tk objects on the main thread, before any later test starts worker threads
        self.assertEqual(res["errors"], [])
        self.assertGreater(steps["n"], 60, "the animation loop barely ran")


class Packaging(unittest.TestCase):
    def test_vsix(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("bv", ROOT / "tools" / "build_vsix.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        z = zipfile.ZipFile(m.build())
        names = z.namelist()
        self.assertIn("extension.vsixmanifest", names)
        self.assertIn("extension/extension.js", names)
        ET.fromstring(z.read("extension.vsixmanifest"))

    def test_site_in_sync(self):
        html = (ROOT / "site" / "features.html").read_text(encoding="utf-8")
        self.assertNotIn("__MASCOTS__", html)
        story = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("__CAT__", story)
        self.assertIn("assets/mishti.js", story)    # the cartoon Mishti
        self.assertTrue((ROOT / "site" / "assets" / "mishti.js").exists())
        self.assertIn("images.unsplash.com", story)  # the opening photo, credited in the footer
        self.assertIn("unsplash.com/@limamauro23", story)
        for scene in ("wake", "hour", "features", "pounce", "team", "atelier", "spec", "install"):
            self.assertIn(f'id="{scene}"', story)
        data = json.loads((ROOT / "wren" / "data" / "mascots.json").read_text())
        self.assertIn(json.dumps(data), html, "run: python tools/build_site.py")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_extension_smoke(self):
        r = subprocess.run(["node", str(ROOT / "tests" / "ext_smoke.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_wren_test_wrapper_exit_codes(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        ok = subprocess.run([sys.executable, "-m", "wren", "test", "--", sys.executable, "-c", "print('hi')"],
                            capture_output=True, text=True, env=env, timeout=60)
        bad = subprocess.run([sys.executable, "-m", "wren", "test", "--", sys.executable, "-c", "raise SystemExit(3)"],
                             capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual((ok.returncode, bad.returncode), (0, 3))
        self.assertIn("tests passed", ok.stdout)

    def test_cli_help(self):
        from wren.cli import main
        with self.assertRaises(SystemExit) as e:
            main(["--version"])
        self.assertEqual(e.exception.code, 0)


# ---------------------------------------------------------------- v0.4: deep research, decide, team, setup
sys.path.insert(0, str(Path(__file__).parent))
from fake_web import fake_fetch as web  # noqa: E402
from wren import decide, deep, team, team_scenarios  # noqa: E402
from wren import setup as wsetup  # noqa: E402

TOPIC = "pothole detection for two-wheeler riders"


class DeepResearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = deep.gather(TOPIC, fetch=web)

    def test_targets_met_and_reported(self):
        c = self.g["coverage"]
        self.assertGreaterEqual(c["papers"], 100)
        self.assertGreaterEqual(c["other"], 50)
        self.assertTrue(c["papers_met"] and c["other_met"])
        self.assertIn("dblp", c["sources_failed"])           # a dead source is reported, not hidden
        self.assertIn("✅", deep.coverage_md(c))

    def test_merges_same_doi_across_indexes(self):
        multi = [s for s in self.g["sources"] if len(s.get("found_in", [])) > 1]
        self.assertTrue(multi, "OpenAlex and Semantic Scholar share DOIs in the fixture")
        self.assertTrue(any("indexed by" in w for s in multi for w in s["why_trust"]))

    def test_retracted_vetoed_and_never_cited(self):
        bad = {s["id"] for s in self.g["sources"] if s["tier"] == "retracted"}
        self.assertTrue(bad)
        self.assertTrue(all(s["credibility"] == 0 for s in self.g["sources"] if s["id"] in bad))
        self.assertFalse(bad & {r["source"] for r in self.g["ledger"]})

    def test_ledger_rows_are_traceable_findings(self):
        ids = {s["id"] for s in self.g["sources"]}
        self.assertTrue(self.g["ledger"])
        for r in self.g["ledger"]:
            self.assertIn(r["source"], ids)
            self.assertTrue(r["url"])
        self.assertTrue(any("%" in r["claim"] for r in self.g["ledger"][:10]), "results beat descriptions")
        self.assertLessEqual(max(sum(r["source"] == x for r in self.g["ledger"]) for x in ids), 2)

    def test_expand_and_offline_coverage(self):
        qs = deep.expand("Real-time pothole detection for two-wheeler riders in Indian cities")
        self.assertGreaterEqual(len(qs), 10)
        self.assertEqual(len(qs), len(set(q.lower() for q in qs)))

        def down(url, **kw):
            raise OSError("offline")
        g = deep.gather("anything", fetch=down)
        self.assertFalse(g["coverage"]["papers_met"])
        self.assertIn("Target not met", deep.coverage_md(g["coverage"]))

    def test_polite_throttle_only_wraps_real_network(self):
        self.assertIs(deep.polite(web), web)
        self.assertIsNot(deep.polite(deep.net.fetch), deep.net.fetch)


class Decide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = decide.brief(TOPIC, "smartphone accelerometer pothole map for riders; all-in-one smart city road "
                                    "platform with drones", fetch=web)

    def test_narrow_buildable_idea_beats_platform(self):
        self.assertIn("accelerometer", self.b["ranked"][0]["idea"])
        loser = self.b["ranked"][1]
        self.assertTrue(any("platform" in f for f in loser["flags"]))
        self.assertTrue(any("Hardware" in f for f in loser["flags"]))

    def test_brief_sections(self):
        md = self.b["markdown"]
        for h in ("Scorecard", "What is certain", "still uncertain", "Assumption map", "Premortem", "How winners present"):
            self.assertIn(h, md)
        self.assertIn(self.b["confidence"], ("high", "medium", "low"))

    def test_fabricated_citations_removed(self):
        text, bad = decide.verify_citations("Use X [S1] because [S999].", {"S1"})
        self.assertEqual(bad, ["S999"])
        self.assertNotIn("[S999]", text)
        self.assertIn("[S1]", text)

    def test_rubrics(self):
        for mode in decide.RUBRICS:
            b = decide.brief(TOPIC, "idea one; idea two", g=deep.gather(TOPIC, fetch=web), mode=mode)
            self.assertEqual(set(b["ranked"][0]["scores"]), set(decide.RUBRICS[mode]))

    def test_split_ideas(self):
        self.assertEqual(decide.split_ideas("a idea; b idea\n- c idea"), ["a idea", "b idea", "c idea"])


class TeamMode(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.d)
        subprocess.run(["git", "config", "user.email", "t@t"], cwd=self.d)
        subprocess.run(["git", "config", "user.name", "t"], cwd=self.d)
        self.plan, self.files = team.init("Citizens report potholes on a city map", "Asha:frontend,Ravi:backend,Meera:ml,Kiran:pitch",
                                          path=self.d)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, rel, text):
        p = self.d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def test_init_writes_contract_owners_and_procedures(self):
        for rel in ("TEAM.md", ".github/CODEOWNERS", ".env.example", "AGENTS.md", ".wren-team/contract.ts",
                    ".wren-team/contract.py", ".wren-team/openapi.yaml", ".wren-team/tasks/asha.md", ".wren-team/mocks/list_reports.json"):
            self.assertTrue((self.d / rel).exists(), rel)
        self.assertEqual(self.plan["entity"]["name"], "Report")
        ids = {e["id"] for e in self.plan["endpoints"]}
        self.assertTrue({"list_reports", "create_report", "get_report", "predict"} <= ids)
        asha = (self.d / ".wren-team/tasks/asha.md").read_text(encoding="utf-8")
        self.assertIn("listReports()", asha)
        self.assertIn("frontend/src/", asha)
        self.assertIn("snake_case", (self.d / ".wren-team/contract.ts").read_text(encoding="utf-8"))
        self.assertTrue((self.d / ".git/hooks/pre-push").exists() or team.install_hook(self.d))

    def test_clean_repo_passes(self):
        self.write("backend/app/main.py", "\n".join(
            f'@app.{e["method"].lower()}("{e["path"]}")\ndef {e["id"]}(): pass' for e in self.plan["endpoints"]))
        r = team.check(self.d)
        self.assertTrue(r["ok"], r["markdown"])

    def test_check_catches_real_integration_breaks(self):
        self.write("backend/app/main.py", 'import os\nK = os.getenv("GEMINI_API_KEY")\n'
                   '@app.get("/api/health")\ndef health(): pass\n@app.get("/api/reports")\ndef list_reports(): pass\n'
                   '@app.get("/api/report/{rid}")\ndef get_report(rid): pass\n')
        self.write("frontend/src/api/client.ts", "const B = import.meta.env.VITE_API_BASE_URL;\n"
                   "export const s = () => fetch(`${B}/api/stats`);\nexport const t = (r) => r.createdAt;\n")
        self.write("backend/.env", "X=1")
        subprocess.run(["git", "add", "-A"], cwd=self.d)
        r = team.check(self.d)
        got = {f["scenario"] for f in r["findings"]}
        self.assertTrue({"S01", "S02", "S03", "S04", "S05", "S06"} <= got, got)
        self.assertNotIn("VITE_API_BASE_URL", " ".join(f["title"] for f in r["findings"] if f["scenario"] == "S05"))
        self.assertFalse(r["ok"])
        s02 = next(f for f in r["findings"] if f["scenario"] == "S02")
        self.assertEqual((s02["file"], s02["line"]), ("backend/app/main.py", 7))
        self.assertIn("Ravi", s02["tell"])

    def test_feature_propagates_to_owners(self):
        r = team.feature("add comments on reports", sender="Asha", path=self.d)
        plan = team.load(self.d)
        self.assertEqual(plan["version"], 2)
        self.assertTrue(any(e["path"] == "/api/reports/{id}/comments" for e in plan["endpoints"]))
        self.assertIn("Ravi", {w for w, _ in r["actions"]})
        self.assertTrue(any(t["id"].startswith("feat-") for t in plan["tasks"]["Ravi"]))
        self.assertIn("comments", (self.d / ".wren-team/contract.ts").read_text(encoding="utf-8") +
                      (self.d / "TEAM.md").read_text(encoding="utf-8"))
        inbox = team.sync("Ravi", self.d, pull=False)
        self.assertIn("comments", inbox["new"])
        self.assertEqual(team.sync("Ravi", self.d, pull=False)["new"], "")  # read once
        r2 = team.feature("rename /api/reports/{id} to /api/report/{id}", sender="Ravi", path=self.d)
        self.assertIn("renamed", r2["change"][0])

    def test_context_for_agents_and_done(self):
        ctx = team.context("Asha", self.d)
        self.assertIn("You may edit only: frontend/src/", ctx)
        self.assertIn("list_reports()", ctx)
        self.assertTrue(team.done("Asha", "fe-1", self.d))
        self.assertTrue(next(t for t in team.load(self.d)["tasks"]["Asha"] if t["id"] == "fe-1")["done"])

    def test_board_moves_never_rewrite_plan_json(self):
        # the web board writes status, change and activity files only, so teammates' pulls don't conflict
        before = (self.d / ".wren-team/plan.json").read_bytes()
        t = team.add_task(self.d, "Ravi", "Load-test the predict route", owner="Asha")["task"]
        team.claim_task("Asha", t["id"], agent="Claude Code", path=self.d)
        team.move("Asha", t["id"], "review", "p95 under 300 ms", agent="Claude Code", path=self.d)
        team.assign_task(self.d, "Ravi", "be-3", "Meera")
        self.assertEqual((self.d / ".wren-team/plan.json").read_bytes(), before)
        plan = team.load(self.d)
        _, got = team._find(plan, t["id"])
        self.assertEqual((team.task_state(got), got["claimed_by"], got.get("agent")), ("review", "Asha", "Claude Code"))
        self.assertEqual(team._find(plan, "be-3")[0], "Meera")
        team.move("Ravi", t["id"], "done", path=self.d)
        self.assertEqual(team.task_state(team._find(team.load(self.d), t["id"])[1]), "done")
        team.move("Ravi", t["id"], "todo", path=self.d)  # reopen
        self.assertEqual(team.task_state(team._find(team.load(self.d), t["id"])[1]), "todo")

    def test_shared_board_people_and_agents(self):
        # a teammate's agent claims Ravi's task, posts, asks for review; only a person can finish it
        r = team.claim_task("Asha", "be-2", agent="Claude Code", path=self.d)
        self.assertEqual(r["owner"], "Ravi")
        self.assertEqual(team.task_state(r["task"]), "doing")
        self.assertIn("Claimed your task **be-2**", team.recent_feed(self.d))
        with self.assertRaises(ValueError):  # no double claims
            team.claim_task("Meera", "be-2", path=self.d)
        team.post("Asha", "stubs return the mock JSON", channel="#backend", agent="Claude Code", path=self.d)
        team.comment("Ravi", "be-2", "check the 404 shape too", path=self.d)
        with self.assertRaises(ValueError):  # agents hand over to review, never straight to done
            team.move("Asha", "be-2", "done", agent="Claude Code", path=self.d)
        team.move("Asha", "be-2", "review", "all routes stubbed", agent="Claude Code", path=self.d)
        cols = team.board_columns(self.d)
        self.assertEqual([t["id"] for t in cols["review"]], ["be-2"])
        self.assertIn("be-2 (Claude Code for Asha)", team.context("Ravi", self.d))  # the owner sees it waiting
        self.assertTrue(team.done("Ravi", "be-2", self.d))
        t = next(t for t in team.load(self.d)["tasks"]["Ravi"] if t["id"] == "be-2")
        self.assertTrue(t["done"])
        ev = team.activity(self.d)
        self.assertEqual([e["verb"] for e in ev], ["claimed", "post", "comment", "review", "done"])
        self.assertEqual(team.activity(self.d, channel="backend")[0]["agent"], "Claude Code")
        text = team.render_activity(ev)
        self.assertIn("Claude Code (agent for Asha) claimed be-2", text)
        self.assertIn("[x] **be-2**", (self.d / ".wren-team/tasks/ravi.md").read_text(encoding="utf-8"))
        self.assertIn("Task board (Wren)", (self.d / "AGENTS.md").read_text(encoding="utf-8"))

    def test_feature_keeps_board_state(self):
        team.claim_task("Asha", "fe-2", path=self.d)
        team.feature("add comments on reports", sender="Asha", path=self.d)
        team.feature("add a photo field", sender="Asha", path=self.d)
        plan = team.load(self.d)
        fe2 = next(t for t in plan["tasks"]["Asha"] if t["id"] == "fe-2")
        self.assertEqual((team.task_state(fe2), fe2["claimed_by"]), ("doing", "Asha"))
        self.assertGreaterEqual(sum(t["id"].startswith("feat-") for t in plan["tasks"]["Ravi"]), 2)  # earlier feature tasks kept
        with self.assertRaises(KeyError):
            team.claim_task("Asha", "nope-9", path=self.d)

    def test_announce_by_role(self):
        e = team.announce("changed the error shape", ["backend"], "Asha", self.d)
        self.assertEqual(e["to"], ["Ravi"])

    def test_scenarios(self):
        self.assertGreaterEqual(len(team_scenarios.SCENARIOS), 30)
        self.assertIn("S13", team_scenarios.markdown())

    def test_norm_path(self):
        self.assertEqual(team.norm_path("${BASE}/api/reports/${id}"), "/api/reports/{id}")
        self.assertEqual(team.norm_path("/api/users/:uid/"), "/api/users/{id}")
        self.assertEqual(team.norm_path("http://localhost:8000/api/x/<int:i>"), "/api/x/{id}")


class Setup(unittest.TestCase):
    def test_decline_changes_nothing(self):
        before = json.dumps(config.load(), sort_keys=True)
        r = wsetup.run(ask=lambda _: "n", out=lambda *_: None)
        self.assertFalse(r["agreed"])
        self.assertEqual(before, json.dumps(config.load(), sort_keys=True))

    def test_agree_grants_and_runs_every_step(self):
        orig = wsetup._which
        wsetup._which = lambda *a: None  # no claude/code/cursor on this machine
        try:
            r = wsetup.run(yes=True, autostart=False, launch=False, out=lambda *_: None)
        finally:
            wsetup._which = orig
        cfg = config.load()
        self.assertTrue(all(cfg["permissions"].values()))
        self.assertTrue(cfg["terms_accepted"].startswith(wsetup.TERMS_VERSION))
        self.assertIn("Second brain", [s["step"] for s in r["steps"]])
        self.assertFalse(any(s["status"] == "fail" and s["step"] in ("Claude Code MCP", "VS Code extension") for s in r["steps"]))


class MCPv4(unittest.TestCase):
    def test_new_tools_listed(self):
        from wren import mcp
        names = {t["name"] for t in mcp.TOOLS}
        self.assertTrue({"wren_deep_research", "wren_decide", "team_context", "team_check", "team_feature", "team_announce",
                         "team_board", "team_claim", "team_review", "team_comment", "team_post", "team_activity"} <= names)
        for t in mcp.TOOLS:
            self.assertTrue(hasattr(mcp.Server, t["name"]), t["name"])


# ---------------------------------------------------------------- v0.5: DebtSight + Scaffold bridge
from wren import debtsight, scaffold_link  # noqa: E402


class DebtSight(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        w = lambda rel, t: ((self.d / rel).parent.mkdir(parents=True, exist_ok=True), (self.d / rel).write_text(t, encoding="utf-8"))
        deep_py = "def handle(a, b, c, d, e, f):\n" + "".join("    " * (k + 1) + f"if a > {k}:\n" for k in range(6)) + "    " * 7 + "return 1\n"
        long_js = "function big(x) {\n" + "".join(f"  let v{k} = x + {k};\n" for k in range(70)) + "  return x;\n}\n"
        dup = "".join(f"total_{k} = compute_value(items, factor={k}) * rate\n" for k in range(8))
        w("app/core.py", deep_py + "\nimport pickle\ndef load(b):\n    return pickle.loads(b)\n"
          "API_KEY = \"sk-proj-abcdefghijklmnopqrstuvwx1234\"\n" + dup)
        w("app/other.py", dup + "\n# TODO: remove this hack\n")
        w("web/util.js", long_js + "const ok = /x/.exec(s);\nconst q = \"SELECT * FROM users WHERE id=\" + id;\n"
          "fetch(\"http://api.example.org/x\")\n")
        w("web/package.json", json.dumps({"dependencies": {"lodash": "4.17.15", "left-pad": "*"}}))
        w("requirements.txt", "requests==2.19.0\nflask\n")
        self.calls = []

        def fake_osv(url, body, timeout=20):
            self.calls.append(body)
            res = []
            for q in body["queries"]:
                bad = q["package"]["name"] in ("lodash", "requests")
                res.append({"vulns": [{"id": "GHSA-aaaa-bbbb-cccc"}, {"id": "CVE-2020-0001"}]} if bad else {})
            return {"results": res}
        self.r = debtsight.scan(self.d, post=fake_osv)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def kinds(self):
        return {(i["type"], i["file"]) for i in self.r["issues"]}

    def test_finds_real_problems_with_file_and_line(self):
        k = self.kinds()
        for want in [("deep_nesting", "app/core.py"), ("too_many_parameters", "app/core.py"),
                     ("unsafe_deserialization", "app/core.py"), ("hardcoded_secret", "app/core.py"),
                     ("long_function", "web/util.js"), ("sql_injection_risk", "web/util.js"),
                     ("insecure_http", "web/util.js"), ("todo_marker", "app/other.py"), ("no_tests", "."),
                     ("unpinned_dependency", "web/package.json")]:
            self.assertIn(want, k)
        self.assertTrue({("duplication", "app/core.py"), ("duplication", "app/other.py")} & k)  # either copy may be "the second"
        sec = next(i for i in self.r["issues"] if i["type"] == "hardcoded_secret")
        self.assertNotIn("abcdefghijklmnop", sec["details"])        # redacted
        self.assertNotIn(("unsafe_exec", "web/util.js"), k)         # JS regex .exec() is not Python exec()

    def test_real_advisories_from_osv_not_simulated(self):
        vul = [i for i in self.r["issues"] if i["type"] == "vulnerable_dependency"]
        self.assertEqual({v["details"].split()[0] for v in vul}, {"lodash", "requests"})
        self.assertTrue(all(v["url"].startswith("https://osv.dev/") for v in vul))
        names = {q["package"]["name"] for q in self.calls[0]["queries"]}
        self.assertNotIn("flask", names)                            # no version → not queried, never guessed

    def test_offline_says_not_checked(self):
        def down(*a, **k):
            raise OSError("offline")
        r = debtsight.scan(self.d, post=down, history=False)
        self.assertFalse(r["dependencies"]["osv"]["checked"])
        self.assertIn("not checked", debtsight.markdown(r))
        self.assertFalse(any(i["type"] == "vulnerable_dependency" for i in r["issues"]))

    def test_honest_coverage_and_scores(self):
        t = self.r["tests"]
        self.assertIsNone(t["measured"])
        (self.d / "coverage").mkdir()
        (self.d / "coverage" / "coverage-summary.json").write_text(json.dumps({"total": {"lines": {"pct": 31.5}}}))
        (self.d / "tests").mkdir()
        (self.d / "tests" / "test_core.py").write_text("def test_x():\n    assert True\n")
        r = debtsight.scan(self.d, check_vulns=False, history=False)
        self.assertEqual(r["tests"]["measured"], 31.5)
        self.assertTrue(any(i["type"] == "low_coverage" for i in r["issues"]))
        s = self.r["summary"]
        self.assertTrue(0 <= s["debt_score"] <= 100 and s["grade"] in "ABCDF")
        self.assertLess(s["security_score"], 60)
        self.assertEqual(s["estimated_cost"], round(s["effort_hours"] * 50))

    def test_outputs_trend_gate_ignore(self):
        paths = debtsight.write_outputs(self.d, self.r)
        self.assertIn("DebtSight report", Path(paths["html"]).read_text(encoding="utf-8"))
        sar = json.loads(Path(paths["sarif"]).read_text())
        self.assertEqual(sar["version"], "2.1.0")
        self.assertTrue(sar["runs"][0]["results"])
        r2 = debtsight.scan(self.d, check_vulns=False)
        self.assertIsNotNone(r2["trend"])
        self.assertFalse(debtsight.gate(self.r, "high"))
        self.assertTrue(debtsight.gate(self.r, None))
        (self.d / ".debtsightignore").write_text("web/*\n")
        r3 = debtsight.scan(self.d, check_vulns=False, history=False)
        self.assertFalse(any(i["file"].startswith("web/util") for i in r3["issues"]))

    def test_original_formula_kept(self):
        self.assertEqual(debtsight.normalize_to_100(0), 0)
        self.assertEqual(debtsight.normalize_to_100(20), 63)


class FakeScaffold:
    """In-memory engine speaking the frozen Scaffold routes (docs/API_CONTRACTS.md)."""
    def __init__(self):
        import http.server
        import threading
        self.contracts, self.tasks, self.decisions = [], [], []
        self.members = [{"id": "11111111-1111-4111-8111-111111111111", "name": "Ravi"}]
        self.auth = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body):
                b = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}")

            def do_GET(self):
                outer.auth.append(self.headers.get("Authorization"))
                if self.headers.get("Authorization") != "Bearer scaffold_test":
                    return self._send(401, {"detail": "bad token"})
                p = self.path.split("/")[-1]
                data = {"contracts": outer.contracts, "tasks": outer.tasks, "members": outer.members,
                        "coordination": {"task_states": {"READY": len(outer.tasks)},
                                         "conflicts": {"contract_collisions": [{"method": "GET", "route": "/api/x"}]},
                                         "who_is_doing_what": [{"name": "Ravi", "open_tasks": outer.tasks[:1]}]}}
                self._send(200, data.get(p, []))

            def do_POST(self):
                outer.auth.append(self.headers.get("Authorization"))
                b, p = self._body(), self.path.split("/")[-1]
                if p == "contracts":
                    outer.contracts.append({**b, "id": f"c{len(outer.contracts)}"})
                    return self._send(201, outer.contracts[-1])
                if p == "tasks":
                    outer.tasks.append({**b, "id": f"t{len(outer.tasks)}", "status": "todo"})
                    return self._send(201, outer.tasks[-1])
                if p == "decisions":
                    outer.decisions.append({**b, "id": "d0"})
                    return self._send(201, outer.decisions[-1])
                if p == "next":
                    return self._send(200, {"action": {"kind": "resolve_conflict", "title": "Resolve the contract conflict",
                                                       "reasons": ["two tasks register GET /api/x"]}})
                self._send(404, {"detail": "nope"})

            def do_PATCH(self):
                self._body()
                self._send(200, {})

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"


class ScaffoldBridge(unittest.TestCase):
    PID = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.fake = FakeScaffold()
        team.init("Citizens report potholes", "Asha:frontend,Ravi:backend", path=self.d)
        os.environ["SCAFFOLD_TOKEN"] = "scaffold_test"
        os.environ.pop("SCAFFOLD_ENGINE_URL", None)
        os.environ.pop("SCAFFOLD_PROJECT_ID", None)

    def tearDown(self):
        self.fake.srv.shutdown()
        os.environ.pop("SCAFFOLD_TOKEN", None)
        shutil.rmtree(self.d, ignore_errors=True)

    def test_connect_writes_scaffold_binding(self):
        p = scaffold_link.connect(self.d, self.fake.url, self.PID)
        b = json.loads(p.read_text())
        self.assertEqual((b["version"], b["project_id"], b["engine_url"]), (1, self.PID, self.fake.url))
        self.assertNotIn("token", p.read_text())
        with self.assertRaises(scaffold_link.ScaffoldError):
            scaffold_link.connect(self.d, "ftp://x", self.PID)

    def test_push_is_idempotent_and_assigns_owners(self):
        scaffold_link.connect(self.d, self.fake.url, self.PID)
        c = scaffold_link.Client.from_root(self.d)
        plan = team.load(self.d)
        out = scaffold_link.push(self.d, plan, c)
        self.assertEqual(out["contracts_created"], len(plan["endpoints"]))
        self.assertTrue(out["decision"])
        self.assertEqual(out["owners_matched"], 1)                   # Ravi joined; Asha hasn't
        self.assertTrue(any("Asha" in w for w in out["warnings"]))
        ravi = [t for t in self.fake.tasks if t.get("owner_id") == self.fake.members[0]["id"]]
        self.assertTrue(ravi and all(t["title"].startswith("[be-") for t in ravi))
        self.assertTrue(all("due_at" in t for t in self.fake.tasks))
        again = scaffold_link.push(self.d, plan, c)
        self.assertEqual((again["contracts_created"], again["tasks_created"]), (0, 0))
        self.assertEqual(len(self.fake.decisions), 1)
        self.assertTrue(all(a == "Bearer scaffold_test" for a in self.fake.auth))

    def test_pull_renders_next_action_and_conflicts(self):
        scaffold_link.connect(self.d, self.fake.url, self.PID)
        md = scaffold_link.pull(scaffold_link.Client.from_root(self.d))["markdown"]
        self.assertIn("Resolve the contract conflict", md)
        self.assertIn("GET /api/x", md)

    def test_bad_token_and_missing_binding_are_clear(self):
        with self.assertRaises(scaffold_link.ScaffoldError) as e:
            scaffold_link.Client.from_root(self.d)
        self.assertIn("not connected", str(e.exception))
        scaffold_link.connect(self.d, self.fake.url, self.PID)
        os.environ["SCAFFOLD_TOKEN"] = "wrong"
        with self.assertRaises(scaffold_link.ScaffoldError) as e:
            scaffold_link.pull(scaffold_link.Client.from_root(self.d))
        self.assertIn("401", str(e.exception))


if __name__ == "__main__":
    unittest.main()


class TeamTogether(unittest.TestCase):
    """Four people, one remote: the things that broke when we simulated a real 4-person online hackathon."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        g = lambda *a, cwd=self.d: subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)  # noqa: E731
        self.g = g
        g("init", "-q", "--bare", "remote.git")
        g("symbolic-ref", "HEAD", "refs/heads/main", cwd=self.d / "remote.git")
        self.lead = self.clone("lead")
        team.init("Overnight agent team that fixes flaky tests", "Perry:agents,Asha:integrations,Ravi:reliability,Meera:pitch",
                  stack="agents", hours=144, path=self.lead,
                  must=["quality gate passing on main", "6 hours unattended with a log", "demo video under 3 minutes", "Use X@Asha"])
        g("add", "-A", cwd=self.lead)
        g("commit", "-qm", "plan", cwd=self.lead)
        g("push", "-q", "origin", "HEAD:main", cwd=self.lead)
        self.a, self.b = self.clone("a"), self.clone("b")
        for c in (self.lead, self.a, self.b):
            team.ensure_merge_driver(c)

    def clone(self, name):
        self.g("clone", "-q", "remote.git", name)
        c = self.d / name
        for k, v in (("user.email", "t@t"), ("user.name", name), ("pull.rebase", "true")):
            self.g("config", k, v, cwd=c)
        if not (c / ".git" / "HEAD").read_text().strip().endswith("main"):
            self.g("checkout", "-q", "-b", "main", cwd=c)
        return c

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def push(self, c, msg):
        self.g("add", "-A", cwd=c)
        self.g("commit", "-qm", msg, cwd=c)
        r = team.sync("x", c)
        self.assertEqual(r["problem"], "", r["problem"])
        self.assertEqual(self.g("push", "-q", "origin", "HEAD:main", cwd=c).returncode, 0)

    def test_agent_plan_and_must_haves(self):
        plan = team.load(self.lead)
        self.assertEqual(plan["entity"]["name"], "Job")
        self.assertEqual({m["role"] for m in plan["members"]}, {"agents", "integrations", "reliability", "pitch"})
        owners = {m["what"]: m["owner"] for m in plan["must"]}
        self.assertEqual(owners["6 hours unattended with a log"], "Ravi")
        self.assertEqual(owners["demo video under 3 minutes"], "Meera")
        self.assertEqual(owners["Use X"], "Asha")
        self.assertEqual(plan["git"]["merge_every_hours"], 4)          # 6-day event, not a 24h sprint
        self.assertTrue(any(t["id"] == "re-2" and "kill -9" in t["do"] for t in plan["tasks"]["Ravi"]))
        self.assertIn("Must-haves to qualify", (self.lead / "TEAM.md").read_text(encoding="utf-8"))

    def test_parallel_features_and_done_dont_conflict(self):
        team.done("Asha", "in-1", self.a)
        team.feature("need /api/runs/{id}/steps", sender="Asha", path=self.a)
        team.done("Ravi", "re-1", self.b)
        team.feature("add a priority field to jobs", sender="Ravi", path=self.b)
        self.push(self.a, "asha")
        self.push(self.b, "ravi")                        # rebases over Asha's push: must not conflict
        self.assertEqual(self.g("diff", "--name-only", "--diff-filter=U", cwd=self.b).stdout.strip(), "")
        self.assertFalse((self.b / ".git" / "rebase-merge").exists())
        self.assertIn("priority", (self.b / ".wren-team/contract.py").read_text(encoding="utf-8"))  # views rebuilt
        self.assertIn("runs_steps", (self.b / ".wren-team/contract.py").read_text(encoding="utf-8"))
        plan = team.load(self.b)
        self.assertEqual(plan["version"], 3)
        self.assertTrue(any(e["path"] == "/api/runs/{id}/steps" for e in plan["endpoints"]))
        self.assertTrue(any(f["name"] == "priority" for f in plan["entity"]["fields"]))
        feats = [t["id"] for ts in plan["tasks"].values() for t in ts if t["id"].startswith("feat-")]
        self.assertGreaterEqual(len({f.split("-")[1] for f in feats}), 2)   # both features' tasks survive
        done = {t["id"] for ts in plan["tasks"].values() for t in ts if t["done"]}
        self.assertTrue({"in-1", "re-1"} <= done)
        self.assertNotIn("frontend", {t for ts in [plan["tasks"]] for t in ts})  # no ghost teammate

    def test_claims_block_duplicate_work_across_clones(self):
        self.assertTrue(team.claim("Ravi", "write the checkpoint and resume logic for jobs", self.b)["ok"])
        self.assertEqual(team.publish([self.b / ".wren-team/status/ravi.json"], "claim", self.b), "")
        team.sync("Meera", self.a)
        r = team.claim("meera", "checkpoint and resume logic for jobs", self.a)
        self.assertFalse(r["ok"])
        self.assertIn("Ravi", r["conflicts"][0])
        self.assertFalse(team.claim("Meera", "re-2", self.a)["ok"])            # Ravi's task
        self.assertTrue(team.claim("Meera", "record the demo video", self.a)["ok"])
        board = team.board(self.a)
        self.assertIn("checkpoint and resume", board)
        self.assertIn("Must-haves to qualify", board)

    def test_assign_and_prompt(self):
        r = team.assign("Meera", "Record a 20s clip of the restart", sender="Perry", path=self.lead)
        plan = team.load(self.lead)
        self.assertTrue(any(t["id"] == r["task_id"] for t in plan["tasks"]["Meera"]))
        team.claim("Ravi", "re-1", self.lead)
        p = team.prompt("Meera", r["task_id"], self.lead)
        self.assertIn("Record a 20s clip", p)
        self.assertIn("Ravi: re-1", p)                                     # sees what teammates are on
        self.assertIn("docs/", p)
        self.assertIn(f"wren team done {r['task_id']}", p)
        new = team.sync("Meera", self.lead, pull=False)["new"]
        self.assertTrue(new.startswith("## "), new)
        self.assertIn(r["task_id"], new)

    def test_hook_does_not_block_without_wren(self):
        h = team.install_hook(self.lead).read_text()
        self.assertIn("command -v wren", h)
        self.assertIn("WREN_SKIP_HOOK", h)

    def test_published_files_dont_block_the_next_pull(self):
        r = team.claim_and_share("Ravi", "re-1", self.b)
        self.assertTrue(r["shared"], r)
        self.assertIn("ravi.json", self.g("ls-files", "--others", cwd=self.b).stdout)   # untracked here, on main there
        team.assign("Ravi", "extra job", sender="Perry", path=self.lead)
        self.push(self.lead, "lead")
        s = team.sync("Ravi", self.b)                                                  # used to abort the pull
        self.assertEqual(s["problem"], "")
        self.assertIn("extra job", s["new"])
        self.assertTrue(any(c["task"] == "re-1" for c in team.status_of(self.b, "Ravi")["claims"]))

    def test_task_branch_sees_claims_published_to_main(self):
        self.g("checkout", "-q", "-b", "meera/pi-1", cwd=self.a)
        self.assertTrue(team.claim_and_share("Ravi", "write the checkpoint and resume logic", self.b)["shared"])
        team.sync("Meera", self.a)
        r = team.claim("Meera", "checkpoint and resume logic", self.a)
        self.assertFalse(r["ok"])

    def test_claim_race_is_rechecked_at_publish(self):
        team.sync("Ravi", self.b)
        team.sync("Meera", self.a)
        mine = team.claim("Ravi", "write the checkpoint and resume logic", self.b)     # both pass the local check
        theirs = team.claim("Meera", "checkpoint and resume logic for jobs", self.a)
        self.assertTrue(mine["ok"] and theirs["ok"])
        self.assertEqual(team.publish([team.status_path(self.b, "Ravi")], "r", self.b), "")
        check = lambda parent, payload: "CONFLICT: x" if team.status_at(self.a, parent, "Ravi")["claims"] else ""  # noqa: E731
        self.assertTrue(team.publish([team.status_path(self.a, "Meera")], "m", self.a, check=check).startswith("CONFLICT"))

    def test_bad_input_is_rejected_or_skipped(self):
        with self.assertRaises(ValueError):
            team.parse_members("Anne-Marie:agents, Anne Marie:pitch")
        with self.assertRaises(ValueError):
            team.assign("Meera", "x", due="by .h", path=self.lead)
        for sub in ("status", "changes"):
            (self.lead / ".wren-team" / sub).mkdir(parents=True, exist_ok=True)
        (self.lead / ".wren-team/status/ravi.json").write_text("[]", encoding="utf-8")
        (self.lead / ".wren-team/changes/x.json").write_text('{"id": "z", "ops": []}', encoding="utf-8")
        self.assertIn("Ravi", team.board(self.lead))                                   # still renders

    def test_same_role_twice_and_reinit(self):
        d = self.d / "two"
        d.mkdir()
        team.init("x", "Asha:agents,Ravi:agents", stack="agents", path=d)
        self.assertTrue(team.claim("Asha", "ag-1", d)["ok"])
        self.assertTrue(team.claim("Ravi", "ag-1", d)["ok"])                          # his own ag-1, not Asha's
        team.done("Asha", "ag-1", d)
        team.init("y", "Asha:agents,Ravi:agents", stack="agents", path=d)            # replaced plan: old records ignored
        self.assertFalse(any(t["done"] for t in team.load(d)["tasks"]["Asha"]))
        mocks = json.loads((d / ".wren-team/mocks/list_runs.json").read_text(encoding="utf-8"))
        self.assertIn("run_id", mocks["items"][0])

    def test_nested_bad_input_and_far_deadlines(self):
        with self.assertRaises(ValueError):
            team.assign("Meera", "x", due="by 999999999999999999999h", path=self.lead)
        self.assertEqual(team.due_clock(team.load(self.lead), "by 999999999999999999999h"), "")
        for sub in ("status", "changes"):
            (self.lead / ".wren-team" / sub).mkdir(parents=True, exist_ok=True)
        pid = team.load(self.lead)["plan_id"]
        (self.lead / ".wren-team/status/ravi.json").write_text(json.dumps({"plan": pid, "claims": [{}]}), encoding="utf-8")
        (self.lead / ".wren-team/changes/y.json").write_text(
            json.dumps({"id": "bad", "plan": pid, "ops": {"rename": [[None, "/api/new"]],
                                                          "add_endpoints": [{"method": "GET", "path": "/api/x"},
                                                                            {"id": "y", "method": "GET", "path": "/api/y"}],
                                                          "add_fields": [{"name": "colour"}]}}), encoding="utf-8")
        self.assertIn("Ravi", team.board(self.lead))
        self.assertIn("/api/jobs", [e["path"] for e in team.load(self.lead)["endpoints"]])
        team.write_files(team.load(self.lead), self.lead)                              # views render too
        (self.lead / ".wren-team/changes/w.json").write_text(
            json.dumps({"id": "w", "plan": pid, "ops": {"rename": "bad"}}), encoding="utf-8")
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            team.sync("Ravi", self.lead, pull=False)                                   # sync renders views: no KeyError
        self.assertIn("w.json", err.getvalue())                                        # bad shape is named

    def test_rename_onto_a_taken_path_is_reported(self):
        self.assertIn("already exists", team.feature("rename /api/jobs to /api/runs", sender="Asha", path=self.lead)["change"][0])
        pid = team.load(self.lead)["plan_id"]
        (self.lead / ".wren-team/changes").mkdir(parents=True, exist_ok=True)
        (self.lead / ".wren-team/changes/z.json").write_text(
            json.dumps({"id": "z", "plan": pid, "ops": {"rename": [["/api/jobs", "/api/runs"]]}}), encoding="utf-8")
        plan = team.load(self.lead)
        self.assertEqual(sorted(e["path"] for e in plan["endpoints"]).count("/api/runs"), 1)   # never merged into one
        self.assertEqual(plan["unapplied_renames"], ["/api/jobs → /api/runs"])

    def test_reinit_ignores_records_from_before_plan_ids(self):
        (self.lead / ".wren-team/status").mkdir(parents=True, exist_ok=True)
        (self.lead / ".wren-team/status/ravi.json").write_text(json.dumps({"done": ["must-1", "re-1"]}), encoding="utf-8")
        self.assertFalse(any(t["done"] for t in team.load(self.lead)["tasks"]["Ravi"]))

    def test_plan_conflict_is_reported_not_crashed(self):
        for c, idea in ((self.lead, "lead idea"), (self.a, "asha idea")):
            pp = c / ".wren-team/plan.json"
            d = json.loads(pp.read_text(encoding="utf-8"))
            d["idea"] = idea
            pp.write_text(json.dumps(d, indent=2), encoding="utf-8")
            self.g("commit", "-qam", idea, cwd=c)
        self.assertEqual(self.g("push", "-q", "origin", "HEAD:main", cwd=self.lead).returncode, 0)
        r = team.sync("Asha", self.a)
        self.assertIn("plan.json", r["problem"])
        self.g("rebase", "--abort", cwd=self.a)

    def test_published_claim_wins_a_timestamp_tie(self):
        pid = team.load(self.a)["plan_id"]
        seen = "2026-12-17T10:00:00.000"
        for base, claims in ((team.snapshot_dir(self.a), [{"task": "re-1", "owner": "Ravi", "what": "x", "t": ""}]),
                             (self.a, [])):
            f = base / ".wren-team/status/ravi.json"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"plan": pid, "seen": seen, "claims": claims}), encoding="utf-8")
        self.assertEqual(len(team.status_of(self.a, "Ravi", pid)["claims"]), 1)
        self.assertEqual(len(team.status_of(self.a, "Ravi", pid, main_only=True)["claims"]), 1)

    def test_identity_zero_missing_files_and_staged_work(self):
        self.assertEqual(team.pick_me(None, "", 0), "0")
        self.assertEqual(team.pick_me("", None, None), "")
        from unittest import mock
        from wren import mcp
        with mock.patch.object(mcp.config, "load", return_value={"team": {"me": 0}}), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("WREN_ME", None)
            self.assertEqual(mcp.Server.__new__(mcp.Server)._me(""), "0")
        d = self.d / "zero"
        d.mkdir()
        team.init("x", "0:agents,Asha:pitch", stack="agents", path=d)
        import contextlib
        import io
        from wren import cli
        out = io.StringIO()
        with mock.patch.object(cli.config, "load", return_value={"team": {"me": 0}}), contextlib.redirect_stdout(out), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("WREN_ME", None)
            cli.main(["-C", str(d), "team", "prompt"])                         # CLI: saved 0, no --me, no WREN_ME
        self.assertIn("ag-1", out.getvalue())
        self.assertIn("not found", team.publish([self.a / ".wren-team/feed/nope.md"], "x", self.a))
        team.assign("Ravi", "check the runner", sender="Perry", path=self.lead)
        self.push(self.lead, "lead")
        (self.b / "src.txt").write_text("v1\n", encoding="utf-8")
        self.g("add", "src.txt", cwd=self.b)
        self.g("commit", "-qm", "src", cwd=self.b)
        (self.b / "src.txt").write_text("v2\n", encoding="utf-8")              # staged edit to a tracked file
        (self.b / "notes.txt").write_text("mine", encoding="utf-8")            # staged new file
        self.g("add", "src.txt", "notes.txt", cwd=self.b)
        self.assertEqual(team.sync("Ravi", self.b)["problem"], "")
        self.assertEqual(sorted(self.g("diff", "--cached", "--name-only", cwd=self.b).stdout.split()),
                         ["notes.txt", "src.txt"])                                                 # still staged

    def test_reused_path_renames_replay_in_any_order(self):
        pid = team.load(self.lead)["plan_id"]
        d = self.lead / ".wren-team/changes"
        d.mkdir(parents=True, exist_ok=True)
        ids = {e["path"]: e["id"] for e in team.load(self.lead)["endpoints"]}
        jobs, runs = ids["/api/jobs"], ids["/api/runs"]
        steps = [["/api/runs", "/api/cases", runs], ["/api/jobs", "/api/runs", jobs], ["/api/runs", "/api/alerts", jobs]]
        for i, rn in enumerate(steps):           # file names sort in the reverse of the order they were made
            (d / f"{9 - i}.json").write_text(json.dumps({"id": str(i), "plan": pid, "ops": {"rename": [rn]}}), encoding="utf-8")
        got = {e["id"]: e["path"] for e in team.load(self.lead)["endpoints"]}
        self.assertEqual((got[runs], got[jobs]), ("/api/cases", "/api/alerts"))

    def test_local_status_edit_wins_a_timestamp_tie(self):
        team.claim("Ravi", "re-1", self.b)                                 # local edit, rev bumped past main's copy
        st = json.loads((self.b / ".wren-team/status/ravi.json").read_text(encoding="utf-8"))
        snap = team.snapshot_dir(self.b) / ".wren-team/status/ravi.json"
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text(json.dumps({**st, "rev": st["rev"] - 1, "claims": []}), encoding="utf-8")   # same seen, older
        self.assertEqual(len(team.status_of(self.b, "Ravi", st["plan"])["claims"]), 1)

    def test_staged_work_survives_an_auto_resolved_generated_conflict(self):
        self.g("rm", "-q", ".github/CODEOWNERS", cwd=self.lead)
        self.g("commit", "-qm", "drop codeowners", cwd=self.lead)
        self.assertEqual(self.g("push", "-q", "origin", "HEAD:main", cwd=self.lead).returncode, 0)
        co = self.b / ".github/CODEOWNERS"
        co.write_text(co.read_text(encoding="utf-8") + "# mine\n", encoding="utf-8")
        self.g("commit", "-qam", "edit codeowners", cwd=self.b)               # modify/delete conflict on a generated file
        (self.b / "notes.txt").write_text("mine", encoding="utf-8")
        (self.b / "src.txt").write_text("v1\n", encoding="utf-8")
        self.g("add", "src.txt", cwd=self.b)
        self.g("commit", "-qm", "src", cwd=self.b)
        (self.b / "src.txt").write_text("v2\n", encoding="utf-8")
        self.g("add", "src.txt", "notes.txt", cwd=self.b)
        self.assertEqual(team.sync("Ravi", self.b)["problem"], "")
        self.assertFalse((self.b / ".git/rebase-merge").exists())
        self.assertEqual(sorted(self.g("diff", "--cached", "--name-only", cwd=self.b).stdout.split()),
                         ["notes.txt", "src.txt"])

    def test_round5_input_and_replay_edges(self):
        with self.assertRaises(ValueError):
            team.parse_members("MeeraK:agents, meerak:pitch")
        pid = team.load(self.lead)["plan_id"]
        d = self.lead / ".wren-team/changes"
        d.mkdir(parents=True, exist_ok=True)
        ep = {"method": "GET", "path": "/api/alerts", "owner": "agents", "consumers": []}
        (d / "0.json").write_text(json.dumps({"id": "r", "plan": pid, "ops": {"rename": [["/api/alerts", "/api/incidents",
                                                                                          "list_alerts"]]}}), encoding="utf-8")
        (d / "1.json").write_text(json.dumps({"id": "a", "plan": pid, "ops": {"add_endpoints": [
            {**ep, "id": "list_alerts"}, {**ep, "id": "../../evil", "path": "/api/evil"}]}}), encoding="utf-8")
        plan = team.load(self.lead)
        paths = {e["id"]: e["path"] for e in plan["endpoints"]}
        self.assertEqual(paths["list_alerts"], "/api/incidents")                     # rename waited for the add
        self.assertNotIn("../../evil", paths)                                          # not a file name escape
        (self.lead / ".wren-team/feed").mkdir(parents=True, exist_ok=True)
        (self.lead / ".wren-team/feed/empty.md").write_text("", encoding="utf-8")
        self.assertIn("Ravi", team.board(self.lead))
        st = self.lead / ".wren-team/status/ravi.json"                                 # old plan, higher rev
        st.parent.mkdir(parents=True, exist_ok=True)
        st.write_text(json.dumps({"plan": "old", "rev": 10, "done": ["re-1"]}), encoding="utf-8")
        snap = team.snapshot_dir(self.lead) / ".wren-team/status/ravi.json"
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text(json.dumps({"plan": pid, "rev": 2, "done": ["re-2"]}), encoding="utf-8")
        self.assertEqual(team.status_of(self.lead, "Ravi", pid)["done"], ["re-2"])

    def test_round5_publish_guards(self):
        self.assertTrue(team.claim_and_share("Ravi", "re-1", self.b)["shared"])        # rev 1 on main, from clone b
        team.sync("Ravi", self.a)
        self.assertTrue(team.claim_and_share("Ravi", "re-2", self.a)["shared"])        # rev 2 on main, from clone a
        team.done("Ravi", "re-1", self.b)                                              # b still on rev 1 → saves rev 2
        problem = team.publish([team.status_path(self.b, "Ravi")], "x", self.b)
        self.assertIn("newer than this machine", problem)                              # doesn't wipe a's claim
        c = self.clone("c")
        team.init("other idea", "Perry:agents,Asha:integrations", stack="agents", path=self.lead)
        self.push(self.lead, "replan")
        team.claim("Perry", "ag-1", c)
        self.assertIn("newer team plan", team.publish([team.status_path(c, "Perry")], "x", c))
        self.g("remote", "set-url", "origin", str(self.d / "nowhere.git"), cwd=c)
        self.g("checkout", "-q", "-b", "topic", cwd=c)                                # no upstream: only the fetch can fail
        self.assertIn("couldn't fetch", team.sync("Perry", c)["problem"])             # offline is reported

    def test_round6_text_fields_numeric_me_and_scaffold_after_failed_share(self):
        from unittest import mock
        import io
        from contextlib import redirect_stderr
        from wren import cli, scaffold_link as sl
        pid = team.load(self.lead)["plan_id"]
        d = self.lead / ".wren-team/changes"
        d.mkdir(parents=True, exist_ok=True)
        (d / "9.json").write_text(json.dumps({"id": "x", "plan": pid, "kind": "assign", "task_id": ["bad"],
                                              "due": 5, "actions": [["Ravi", "wire the alerts"]]}), encoding="utf-8")
        err = io.StringIO()
        with redirect_stderr(err):
            plan = team.load(self.lead)                                                # no TypeError
        self.assertIn("wire the alerts", [t["do"] for t in plan["tasks"]["Ravi"]])
        self.assertIn("broken task_id in", err.getvalue())                            # named, not silent
        st = self.lead / ".wren-team/status/ravi.json"
        st.parent.mkdir(parents=True, exist_ok=True)
        st.write_text(json.dumps({"plan": pid, "rev": 3, "done": "re-1"}), encoding="utf-8")
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(team.status_of(self.lead, "Ravi", pid)["done"], [])
        self.assertIn("broken done in", err.getvalue())
        st.write_text(json.dumps({"plan": pid, "rev": 4, "done": ["re-1", 7, ""]}), encoding="utf-8")
        team._warned.clear()                                                           # warnings are once per run
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(team.status_of(self.lead, "Ravi", pid)["done"], ["re-1"])
        self.assertIn("ravi.json", err.getvalue())
        b = Brain(self.lead)
        with mock.patch.dict(os.environ, {"WREN_ME": ""}), \
                mock.patch("wren.config.load", return_value={"team": {"me": 0}}):
            self.assertTrue(b.remember("x").name.endswith("-0.md"))                      # numeric name kept
        with mock.patch.dict(os.environ, {"WREN_ME": ""}), \
                mock.patch("wren.config.load", return_value={"team": {"me": ["x"]}}):
            self.assertNotIn("-", b.remember("x").name[len("2026-12-17"):].replace(".md", ""))  # anonymous
        pushed = []
        with mock.patch.object(team, "publish", return_value="git push failed"), \
                mock.patch.object(sl, "read_binding", return_value={"project": "p"}), \
                mock.patch.object(sl.Client, "from_root", return_value=None), \
                mock.patch.object(sl, "push", side_effect=lambda *a: pushed.append(1) or
                                  {"contracts_created": 1, "tasks_created": 1}):
            with self.assertRaises(SystemExit) as e:
                cli.main(["-C", str(self.lead), "team", "feature", "add", "a", "notes", "field", "--me", "Perry"])
        self.assertEqual(pushed, [1])                                                  # Scaffold still updated
        self.assertIn("NOT shared", str(e.exception.code))                            # and the failure still exits

    def test_round7_long_endpoint_ids_and_published_bytes_are_the_checked_bytes(self):
        r = team.feature("need /api/" + "a" * 82, "Perry", self.lead)
        eid = [e["id"] for e in team.load(self.lead)["endpoints"] if e["path"] == "/api/" + "a" * 82]
        self.assertEqual(len(eid), 1)                                                  # kept after reload
        self.assertLessEqual(len(eid[0]), 81)
        self.assertTrue(any(eid[0] in c for c in r["change"]))
        self.assertTrue(team.claim_and_share("Meera", "checkpoint resume", self.b)["shared"])
        team.sync("Ravi", self.a)
        team.claim("Ravi", "checkpoint resume", self.a, force=True)                    # local only, never shared
        res = team.claim_and_share("Ravi", "record demo video", self.a)
        self.assertFalse(res["shared"])
        self.assertIn("unshared claim", res["problem"])                               # not slipped onto main
        f = team.status_path(self.a, "Ravi")

        def swap(parent, payload):                                                     # a concurrent edit mid-publish
            f.write_text(json.dumps({"claims": [{"what": "sneaked in"}]}), encoding="utf-8")
            return ""
        team.release("Ravi", "checkpoint resume", self.a)
        sent = f.read_bytes()
        self.assertEqual(team.publish([f], "x", self.a, check=swap), "")
        self.g("fetch", "-q", "origin", "main", cwd=self.a)
        main = subprocess.run(["git", "show", "origin/main:.wren-team/status/" + f.name], cwd=self.a,
                              capture_output=True).stdout
        self.assertEqual(main, sent)                                                   # the checked bytes, not the swap

    def test_round8_base_plan_ids_stay_in_mocks_and_parked_files_survive_a_kill(self):
        import io
        from contextlib import redirect_stderr
        raw = team.load(self.lead, raw=True)
        raw["endpoints"].append({"id": "../../escaped", "method": "GET", "path": "/api/x", "owner": "agents",
                                 "consumers": []})
        team.save(raw, self.lead)
        with redirect_stderr(io.StringIO()):
            team.write_files(team.load(self.lead), self.lead)
        self.assertFalse((self.lead / "escaped.json").exists())                        # nothing written outside mocks/
        self.assertFalse((self.lead.parent / "escaped.json").exists())
        mine = self.a / ".wren-team/feed/unshared-note.md"                            # local only, never published
        mine.parent.mkdir(parents=True, exist_ok=True)
        mine.write_text("only copy", encoding="utf-8")
        parked = team._park_untracked(self.a)                                          # ...and the process dies here
        self.assertIn(".wren-team/feed/unshared-note.md", parked)
        self.assertFalse(mine.exists())
        self.assertTrue((team._parking(self.a) / ".wren-team/feed/unshared-note.md").exists())  # kept on disk
        team.sync("Ravi", self.a)                                                      # the next sync puts it back
        self.assertEqual(mine.read_text(encoding="utf-8"), "only copy")

    def test_round9_distinct_paths_get_distinct_ids_and_parked_files_come_back_everywhere(self):
        import io
        from contextlib import redirect_stderr
        long = "/api/" + "a" * 81
        for p in (long + "/one", long + "/two", "/api/1", "/api/ep_1"):
            team.feature("need " + p, "Perry", self.lead)
        paths = {e["path"] for e in team.load(self.lead)["endpoints"]}
        for p in (long + "/one", long + "/two", "/api/1", "/api/ep_1"):
            self.assertIn(p, paths)                                                    # none dropped as "already there"
        for p in ("/api/foo/bar", "/api/foo_bar", "/api/foo/{id}bar"):                  # all snake to foo_bar
            team.feature("need " + p, "Perry", self.lead)
        paths = {e["path"] for e in team.load(self.lead)["endpoints"]}
        for p in ("/api/foo/bar", "/api/foo_bar", "/api/foo/{id}bar"):
            self.assertIn(p, paths)
        note = self.a / ".wren-team/feed/unshared-note.md"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text("only copy", encoding="utf-8")
        team._park_untracked(self.a)                                                   # killed here
        team.sync("Ravi", self.a, pull=False)                                          # --no-pull still restores it
        self.assertEqual(note.read_text(encoding="utf-8"), "only copy")
        team._park_untracked(self.a)                                                   # killed again
        self.g("checkout", "-q", "-b", "no-upstream", cwd=self.a)
        team.sync("Ravi", self.a)                                                      # branch without an upstream
        self.assertTrue(any("only copy" in str(e) for e in team.feed_entries(self.a)))   # visible to the feed
        self.assertEqual(note.read_text(encoding="utf-8"), "only copy")
        st = team.status_path(self.a, "Ravi")                                          # newer write after a kill
        st.parent.mkdir(parents=True, exist_ok=True)
        st.write_text(json.dumps({"rev": 1, "claims": [], "done": []}), encoding="utf-8")
        self.g("rm", "-q", "--cached", "--ignore-unmatch", str(st.relative_to(self.a)), cwd=self.a)
        team._park_untracked(self.a)
        st.write_text(json.dumps({"rev": 5, "claims": [], "done": [], "note": "newer"}), encoding="utf-8")
        with redirect_stderr(io.StringIO()):
            team.sync("Ravi", self.a, pull=False)
        self.assertIn("newer", st.read_text(encoding="utf-8"))                         # parked rev 1 didn't win

    def test_round10_restore_conflicts_keep_both_copies(self):
        import io
        from contextlib import redirect_stderr
        st = team.status_path(self.a, "Ravi")
        st.parent.mkdir(parents=True, exist_ok=True)
        self.g("rm", "-q", "--cached", "--ignore-unmatch", str(st.relative_to(self.a)), cwd=self.a)
        st.write_text(json.dumps({"rev": 10, "claims": [], "done": [], "note": "parked"}), encoding="utf-8")
        team._park_untracked(self.a)                                                   # killed with rev 10 parked
        team.save_status(self.a, "Ravi", {"claims": [], "done": [], "note": "after kill"})
        self.assertGreater(json.loads(st.read_text(encoding="utf-8"))["rev"], 10)      # counts the parked copy
        with redirect_stderr(io.StringIO()):
            team.sync("Ravi", self.a, pull=False)
        self.assertIn("after kill", st.read_text(encoding="utf-8"))
        kept = team.private_dir(self.a) / "team-kept"
        self.assertTrue(any("parked" in f.read_text(encoding="utf-8") for f in kept.rglob("*") if f.is_file()))
        note = self.a / ".wren-team/feed/n.md"
        note.write_text("old", encoding="utf-8")
        team._park_untracked(self.a)                                                   # killed
        note.write_text("new", encoding="utf-8")                                       # a different copy appears
        err = io.StringIO()
        with redirect_stderr(err):
            team.sync("Ravi", self.a)                                                  # recover, then a real pull
        self.assertEqual(note.read_text(encoding="utf-8"), "new")
        self.assertTrue(any(f.read_text(encoding="utf-8") == "old" for f in kept.rglob("n.md.*")))  # not overwritten
        self.assertIn("team-kept", err.getvalue())

    def test_status_at_tells_unreadable_from_absent(self):
        self.g("fetch", "-q", "origin", "main", cwd=self.a)
        head = subprocess.run(["git", "rev-parse", "origin/main"], cwd=self.a, capture_output=True, text=True).stdout.strip()
        self.assertEqual(team.status_at(self.a, head, "Nobody")["claims"], [])                 # absent: empty, valid
        self.assertIsNone(team.status_at(self.a, "0" * 40, "Ravi"))                             # listing failed: unknown

    def test_failed_staged_lookup_stops_the_pull(self):
        from unittest import mock
        f = self.b / "src.txt"
        f.write_text("staged work", encoding="utf-8")
        self.g("add", "src.txt", cwd=self.b)
        real = subprocess.run

        def flaky(cmd, *a, **k):
            if cmd[:2] == ["git", "ls-files"] and "-s" in cmd:
                return subprocess.CompletedProcess(cmd, 128, "", "fatal: index locked")
            return real(cmd, *a, **k)
        with mock.patch.object(team.subprocess, "run", side_effect=flaky):
            problem = team.sync("Ravi", self.b)["problem"]
        self.assertIn("nothing was pulled", problem)
        staged = real(["git", "diff", "--cached", "--name-only"], cwd=self.b, capture_output=True, text=True).stdout
        self.assertIn("src.txt", staged)                                               # still staged, not "deleted"

    def test_round11_parked_status_is_built_on_and_every_publish_checks_claims(self):
        import io
        from contextlib import redirect_stderr
        st = team.status_path(self.a, "Ravi")
        st.parent.mkdir(parents=True, exist_ok=True)
        self.g("rm", "-q", "--cached", "--ignore-unmatch", str(st.relative_to(self.a)), cwd=self.a)
        pid = team.load(self.a)["plan_id"]
        st.write_text(json.dumps({"plan": pid, "rev": 10, "claims": [], "done": ["re-1"]}), encoding="utf-8")
        team._park_untracked(self.a)                                                   # killed: re-1 only parked
        with redirect_stderr(io.StringIO()):
            team.done("Ravi", "re-3", self.a)
        done = json.loads(st.read_text(encoding="utf-8"))["done"]
        self.assertEqual(sorted(done), ["re-1", "re-3"])                               # earlier completion kept
        self.assertTrue(team.claim_and_share("Meera", "checkpoint resume", self.b)["shared"])
        team.claim("Ravi", "checkpoint resume", self.a, force=True)                    # local only, overlapping
        problem = team.publish([st], "Ravi finished re-3", self.a)                     # the `done` route: no check=
        self.assertIn("unshared claim", problem)

    def test_round12_records_from_a_replaced_plan_are_not_published(self):
        pid = team.load(self.a)["plan_id"]
        st = team.status_path(self.a, "Ravi")
        st.parent.mkdir(parents=True, exist_ok=True)
        st.write_text(json.dumps({"plan": "old-plan", "rev": 1, "claims": [], "done": []}), encoding="utf-8")
        problem = team.publish([st], "stale status", self.a)                          # checkout and main agree on pid
        self.assertIn("earlier team plan", problem)
        ch = self.a / team.TEAM_DIR / "changes" / "stale.json"
        ch.parent.mkdir(parents=True, exist_ok=True)
        ch.write_text(json.dumps({"id": "stale", "plan": "old-plan", "ops": {}}), encoding="utf-8")
        self.assertIn("earlier team plan", team.publish([ch], "stale change", self.a))
        ch.write_text(json.dumps({"id": "stale", "plan": pid, "ops": {}}), encoding="utf-8")
        self.assertEqual(team.publish([ch], "current change", self.a), "")             # current-plan record goes out

    def test_round12_forced_claim_publishes_and_failed_recovery_stops(self):
        from unittest import mock
        self.assertTrue(team.claim_and_share("Meera", "checkpoint resume", self.b)["shared"])
        res = team.claim_and_share("Ravi", "checkpoint resume", self.a, force=True)
        self.assertTrue(res["shared"], res["problem"])                                 # force covers this claim
        pid = team.load(self.a)["plan_id"]
        st = team.status_path(self.a, "Ravi")
        rel = st.relative_to(self.a).as_posix()
        self.g("rm", "-q", "--cached", "--ignore-unmatch", rel, cwd=self.a)
        parked = team._parking(self.a) / rel
        parked.parent.mkdir(parents=True, exist_ok=True)
        parked.write_text(json.dumps({"plan": pid, "rev": 50, "claims": [], "done": ["re-1"]}), encoding="utf-8")
        st.write_text(json.dumps({"plan": pid, "rev": 60, "claims": [], "done": ["re-2"]}), encoding="utf-8")
        before = (parked.read_bytes(), st.read_bytes())
        with mock.patch.object(team, "_set_aside", side_effect=OSError("disk full")):
            self.assertIn("nothing was pulled", team._pull(self.a))                    # pull refuses to re-park
            self.assertEqual((parked.read_bytes(), st.read_bytes()), before)           # both copies intact
            with self.assertRaises(ValueError):
                team.done("Ravi", "re-3", self.a)                                      # update refuses to build past it
            self.assertEqual((parked.read_bytes(), st.read_bytes()), before)

    def test_round12_failed_snapshot_refresh_after_publish_is_reported(self):
        import io
        from contextlib import redirect_stderr
        from unittest import mock
        st = team.update_status(self.a, "Ravi", lambda s: s.update(done=["re-1"])) and team.status_path(self.a, "Ravi")
        err = io.StringIO()
        with mock.patch.object(team, "refresh_snapshot", return_value=False), redirect_stderr(err):
            self.assertEqual(team.publish([st], "Ravi done", self.a), "")             # the publish still succeeded
        self.assertIn("couldn't refresh your local copy", err.getvalue())

    def test_staged_non_ascii_path_survives(self):
        team.assign("Ravi", "check the runner", sender="Perry", path=self.lead)
        self.push(self.lead, "lead")
        f = self.b / "café.txt"
        f.write_text("v1\n", encoding="utf-8")
        self.g("add", "café.txt", cwd=self.b)
        self.g("commit", "-qm", "c", cwd=self.b)
        f.write_text("v2\n", encoding="utf-8")
        self.g("add", "café.txt", cwd=self.b)
        self.assertEqual(team.sync("Ravi", self.b)["problem"], "")
        self.assertIn("caf", self.g("-c", "core.quotepath=false", "diff", "--cached", "--name-only", cwd=self.b).stdout)

    def test_claim_refresh_keeps_unread_messages(self):
        team.assign("Ravi", "look at the flaky test list", sender="Perry", path=self.lead)
        self.push(self.lead, "lead")
        team.claim_and_share("Ravi", "re-1", self.b)
        self.assertIn("flaky test list", team.sync("Ravi", self.b)["new"])          # still unread after the claim
