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
    """Byte the pixel cat: sprites, brain, CLI hooks."""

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
        self.assertTrue(reached, "Byte should leap up after a toy on a window")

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
        """Opens Byte for real, drags/throws it, pets it, plays, and checks no Tk callback errored."""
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
        html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("__MASCOTS__", html)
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


if __name__ == "__main__":
    unittest.main()
