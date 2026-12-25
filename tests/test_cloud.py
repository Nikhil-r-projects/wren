"""Agent channel and the online group.

The online tests run the real edge function (cloud/supabase/functions/wren/index.ts) under Deno with an in-memory
stand-in for the database (cloud/test/fake_supabase.ts), so the same code that runs on Supabase is exercised.
They are skipped when Deno isn't installed.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wren import agentbus, cloud  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

DIFF = """diff --git a/backend/app/main.py b/backend/app/main.py
--- a/backend/app/main.py
+++ b/backend/app/main.py
@@ -1,0 +1,9 @@
+@app.post("/api/reports/{report_id}/photos")
+async def upload_photo(report_id: str, file: UploadFile) -> PhotoOut:
+    key = os.environ["PHOTO_BUCKET"]
+def _helper(x):
+class PhotoOut(BaseModel):
diff --git a/frontend/src/api/client.ts b/frontend/src/api/client.ts
--- a/frontend/src/api/client.ts
+++ b/frontend/src/api/client.ts
@@ -3,2 +3,3 @@
-export async function listReports(page: number): Promise<Page<Report>> {
+export async function listReports(cursor?: string): Promise<Page<Report>> {
+export const uploadPhoto = async (reportId: string, file: File): Promise<Photo> => {
-export function oldThing(a: number) {
diff --git a/frontend/src/screens/ReportForm.tsx b/frontend/src/screens/ReportForm.tsx
--- /dev/null
+++ b/frontend/src/screens/ReportForm.tsx
@@ -0,0 +1 @@
+export default function ReportForm(props: Props) {
diff --git a/README.md b/README.md
+++ b/README.md
+export function notCode() {
"""


class Diffs(unittest.TestCase):
    def test_parse(self):
        d = agentbus.parse_diff(DIFF)
        got = {(s["kind"], s["name"]): s for s in d["built"]}
        self.assertIn(("endpoint", "POST /api/reports/{id}/photos"), got)
        self.assertEqual(got[("function", "upload_photo")]["signature"], "upload_photo(report_id: str, file: UploadFile) -> PhotoOut")
        self.assertIn(("env", "PHOTO_BUCKET"), got)
        self.assertIn(("type", "PhotoOut"), got)
        self.assertNotIn(("function", "_helper"), got)  # private helpers stay quiet
        self.assertEqual(got[("function", "uploadPhoto")]["signature"], "uploadPhoto(reportId: string, file: File) -> Promise<Photo>")
        self.assertIn(("component", "ReportForm"), got)
        self.assertNotIn(("function", "notCode"), got)  # markdown isn't code
        self.assertEqual([s["name"] for s in d["changed"]], ["listReports"])
        self.assertEqual([s["name"] for s in d["removed"]], ["oldThing"])
        self.assertIn("README.md", d["files"])


def git(cwd, *a):
    subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)


def repo():
    d = Path(tempfile.mkdtemp())
    git(d, "init", "-q", "-b", "main")
    git(d, "config", "user.email", "t@t")
    git(d, "config", "user.name", "t")
    return d


def commit(d, rel, text, msg):
    p = d / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", msg)


class LocalChannel(unittest.TestCase):
    """No online group: notes travel through .wren-team/ in git."""
    def setUp(self):
        self.d = repo()
        self.env = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.env)
        shutil.rmtree(self.d, ignore_errors=True)

    def test_publish_inbox_conflict(self):
        os.environ["WREN_ME"], os.environ["WREN_AGENT"] = "Nikhil", "Claude Code"
        commit(self.d, "backend/app/main.py", '@app.get("/api/reports")\ndef list_reports(limit: int = 20) -> Page:\n    pass\n', "list reports")
        out = agentbus.publish(self.d)
        self.assertEqual(len(out["sent"]), 1)
        self.assertIsNone(agentbus.publish(self.d))  # same commit twice: nothing
        os.environ["WREN_ME"], os.environ["WREN_AGENT"] = "Malay", "Codex"
        ev = agentbus.inbox(self.d)["events"]
        self.assertEqual(len(ev), 1)
        text = agentbus.render(ev, hook=True)
        self.assertIn("Nikhil's agent (Claude Code)", text)
        self.assertIn("`GET /api/reports`", text)
        self.assertEqual(agentbus.render(agentbus.inbox(self.d)["events"]), "")  # read once
        r = agentbus.note(self.d, "my version", "built", [{"kind": "function", "name": "list_reports", "signature": "list_reports(page: int)"}])
        self.assertEqual(r["conflicts"][0]["theirs_owner"], "Nikhil")
        reg = {(s["kind"], s["name"]): s for s in agentbus.registry(self.d)}
        self.assertEqual(reg[("function", "list_reports")]["owner"], "Nikhil")  # the first declaration stands until they agree

    def test_uses_links(self):
        os.environ["WREN_ME"], os.environ["WREN_AGENT"] = "Farhan", "Claude Code"
        commit(self.d, "ml/predict.py", "def predict(text: str) -> dict:\n    pass\n", "predict stub")
        agentbus.publish(self.d)
        os.environ["WREN_ME"], os.environ["WREN_AGENT"] = "Malay", "Codex"
        commit(self.d, "frontend/src/api/client.ts", "export const score = (t: string) => predict(t)\nconst predictor = 1\n", "call predict")
        out = agentbus.publish(self.d)
        self.assertEqual([(u["name"], u["owner"]) for u in out["uses"]], [("predict", "Farhan")])
        self.assertIn("Farhan's `predict`", agentbus.backend(self.d).feed()["events"][-1]["detail"])
        links = agentbus.backend(self.d).registry()["links"]
        self.assertEqual([(l["owner"], l["file"], l["to_name"], l["to_owner"]) for l in links],
                         [("Malay", "frontend/src/api/client.ts", "predict", "Farhan")])

    def test_hooks_install(self):
        done = agentbus.install_hooks(self.d)
        self.assertIn("agents publish", (self.d / ".git/hooks/post-commit").read_text())
        s = json.loads((self.d / ".claude/settings.local.json").read_text())
        self.assertIn("agents inbox --hook", json.dumps(s["hooks"]["UserPromptSubmit"]))
        self.assertIn("Agent channel (Wren)", (self.d / "AGENTS.md").read_text())
        agentbus.install_hooks(self.d)  # idempotent
        self.assertEqual((self.d / ".git/hooks/post-commit").read_text().count("agents publish"), 1)
        self.assertEqual(len(json.loads((self.d / ".claude/settings.local.json").read_text())["hooks"]["UserPromptSubmit"]), 1)
        self.assertTrue(done)


class LocalBoards(unittest.TestCase):
    def test_save_conflict_delete(self):
        from wren import boards
        d = repo()
        try:
            data = {"nodes": [{"id": "a", "t": "rect", "x": 0, "y": 0, "w": 10, "h": 10, "text": "A"}, {"id": "b", "t": "ellipse", "x": 50, "y": 0, "w": 10, "h": 10}],
                    "edges": [{"id": "e", "a": "a", "b": "b", "end": False}]}
            b = boards.save(d, "Asha", {"name": "Plan", "data": data})
            self.assertTrue((d / ".wren-team/boards" / f"{b['id']}.json").exists())
            self.assertEqual(boards.save(d, "Ravi", {"id": b["id"], "name": "Plan", "data": data, "version": 1})["version"], 2)
            with self.assertRaises(boards.Conflict):
                boards.save(d, "Asha", {"id": b["id"], "name": "Plan", "data": data, "version": 1})
            self.assertEqual(boards.get(d, b["id"])["data"]["edges"][0]["end"], False)
            with self.assertRaises(boards.BoardError):
                boards.delete(d, "Ravi", b["id"], is_admin=False)
            boards.delete(d, "Asha", b["id"], is_admin=False)
            self.assertEqual(boards.list_boards(d), [])
        finally:
            shutil.rmtree(d, ignore_errors=True)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@unittest.skipUnless(shutil.which("deno"), "deno not installed")
class Online(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        env = {**os.environ, "SUPABASE_URL": "x", "SUPABASE_SERVICE_ROLE_KEY": "y", "DENO_NO_UPDATE_CHECK": "1"}
        cls.proc = subprocess.Popen(["deno", "run", "--quiet", "--allow-net", "--allow-env", f"--import-map={ROOT}/cloud/test/import_map.json",
                                     f"{ROOT}/cloud/supabase/functions/wren/index.ts"], cwd=ROOT / "cloud/test",
                                    env={**env, "PORT": str(cls.port)}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        cls.base = "http://127.0.0.1:8000/functions/v1/wren"
        for _ in range(60):
            try:
                urllib.request.urlopen(cls.base + "/health", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("deno server didn't start")
        cls.api = cloud.Client(cls.base)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(5)

    def k(self, key):
        return cloud.Client(self.base, key)

    def raw(self, method, path, body=None, token=None, profile=None):
        req = urllib.request.Request(self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", **({"X-Wren-Token": token} if token else {}),
                                              **({"X-Wren-Profile": profile} if profile else {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_profiles_and_workspaces(self):
        a = self.api.call("POST", "/group/create", {"name": "JalSentinel", "me": "Nikhil"})
        st, pr = self.raw("POST", "/profile/create", {"name": "Nikhil R", "bio": "ECE, MSRIT", "skills": "verilog, python"}, token=a["key"])
        self.assertEqual(st, 200)
        P = pr["key"]
        self.assertTrue(P.startswith("wp_"))
        self.assertEqual(pr["profile"]["skills"], ["verilog", "python"])
        b = self.api.call("POST", "/group/create", {"name": "RAS club app", "me": "Nikhil", "kind": "project", "deadline": "2027-02-01"})
        self.assertEqual(self.raw("POST", "/me/attach", {}, token=b["key"], profile=P)[0], 200)
        other = self.api.call("POST", "/group/create", {"name": "NTT paper", "me": "Malay"})
        code = self.k(other["key"]).call("GET", "/group")["group"]["invite"]
        c = self.api.call("POST", "/group/join", {"code": code, "name": "Nikhil"})
        self.raw("POST", "/me/attach", {}, token=c["key"], profile=P)
        st, me = self.raw("GET", "/me", profile=P)
        ws = {w["name"]: w for w in me["workspaces"]}
        self.assertEqual(set(ws), {"JalSentinel", "RAS club app", "NTT paper"})
        self.assertEqual((ws["RAS club app"]["rank"], ws["NTT paper"]["rank"], ws["NTT paper"]["members"]), ("leader", "member", 2))
        # a new device opens a workspace it has no key for yet
        st, op = self.raw("POST", "/me/open", {"group": c["group"]}, profile=P)
        self.assertEqual(self.k(op["key"]).call("GET", "/group")["group"]["me"], "Nikhil")
        self.assertEqual(self.raw("POST", "/me/open", {"group": "nope"}, profile=P)[0], 404)
        # teammates see the profile, not the other groups
        self.raw("POST", "/me/update", {"github": "https://github.com/Nikhil-r-projects", "status": "on the NTT paper"}, profile=P)
        self.assertEqual(self.raw("POST", "/me/update", {"github": "not a name!"}, profile=P)[0], 400)
        nik = next(m for m in self.k(other["key"]).call("GET", "/group")["group"]["members"] if m["name"] == "Nikhil")
        self.assertEqual((nik["profile"]["github"], nik["profile"]["bio"]), ("Nikhil-r-projects", "ECE, MSRIT"))
        self.assertNotIn("workspaces", nik["profile"])
        # sign in on another device with a one-time code
        dc = self.raw("POST", "/me/device-code", {}, profile=P)[1]["code"]
        st, red = self.raw("POST", "/device/redeem", {"code": dc})
        self.assertEqual((red["kind"], len(red["workspaces"])), ("profile", 3))
        self.assertEqual(self.raw("GET", "/me", profile=red["profile_key"])[0], 200)
        # another profile can't take over Nikhil's membership
        P2 = self.raw("POST", "/profile/create", {"name": "Someone"})[1]["key"]
        self.assertEqual(self.raw("POST", "/me/attach", {}, token=b["key"], profile=P2)[0], 403)
        self.assertEqual(self.raw("GET", "/me", profile="wp_nope")[0], 401)
        # removed from a group: it drops out of the list
        self.k(other["key"]).call("POST", "/group/remove", {"name": "Nikhil"})
        self.assertEqual({w["name"] for w in self.raw("GET", "/me", profile=P)[1]["workspaces"]}, {"JalSentinel", "RAS club app"})

    def test_boards(self):
        a = self.api.call("POST", "/group/create", {"name": "Drawn", "me": "Nikhil"})
        N = self.k(a["key"])
        code = N.call("GET", "/group")["group"]["invite"]
        M = self.k(self.api.call("POST", "/group/join", {"code": code, "name": "Malay"})["key"])
        data = {"nodes": [{"id": "a", "t": "rect", "x": 0, "y": 0, "w": 160, "h": 50, "text": "API", "c": 2},
                          {"id": "b", "t": "cyl", "x": 300, "y": 0, "w": 160, "h": 60, "text": "DB"},
                          {"id": "x", "t": "script", "x": 0, "y": 0, "w": 1, "h": 1}, {"id": "d", "t": "draw", "x": 1e12, "y": "nan", "w": 5, "h": 5, "pts": [[0, 0], [3, 4]]}],
                "edges": [{"id": "e", "a": "a", "b": "b", "text": "SQL"}, {"id": "bad", "a": "a", "b": "missing"}]}
        b = N.call("POST", "/board/save", {"name": "Architecture", "data": data})["board"]
        full = M.call("GET", f"/board?id={b['id']}")["board"]
        self.assertEqual([n["t"] for n in full["data"]["nodes"]], ["rect", "cyl", "draw"])   # unknown shapes dropped
        self.assertEqual(full["data"]["nodes"][2]["x"], 1e6)                                      # numbers clamped
        self.assertEqual([e["id"] for e in full["data"]["edges"]], ["e"])                         # dangling arrows dropped
        self.assertTrue(any("drew a new diagram" in e["detail"] for e in N.call("GET", "/team/activity?channel=general")["events"]))
        v = M.call("POST", "/board/save", {"id": b["id"], "name": "Architecture", "data": data, "version": 1})["board"]["version"]
        self.assertEqual(v, 2)
        with self.assertRaises(cloud.CloudError) as e:   # Nikhil still holds version 1
            N.call("POST", "/board/save", {"id": b["id"], "name": "Architecture", "data": data, "version": 1})
        self.assertEqual(e.exception.status, 409)
        st, body = self.raw("POST", "/board/save", {"id": b["id"], "name": "x", "data": data, "version": 1}, token=a["key"])
        self.assertEqual((st, body["board"]["version"], body["board"]["updated_by"]), (409, 2, "Malay"))
        self.assertEqual(M.call("GET", "/boards")["boards"][0]["updated_by"], "Malay")
        # agents read, never draw
        dc = M.call("POST", "/device/code", {"kind": "agent", "label": "Codex"})["code"]
        d = repo()
        try:
            cloud.link(d, self.base, dc)
            ag = cloud.client(d)
            self.assertEqual(len(ag.call("GET", "/boards")["boards"]), 1)
            with self.assertRaises(cloud.CloudError):
                ag.call("POST", "/board/save", {"name": "agent art", "data": data})
        finally:
            shutil.rmtree(d, ignore_errors=True)
        with self.assertRaises(cloud.CloudError) as e:   # Malay didn't make it and isn't an admin
            M.call("POST", "/board/delete", {"id": b["id"]})
        self.assertEqual(e.exception.status, 403)
        with self.assertRaises(cloud.CloudError) as e:
            N.call("POST", "/board/save", {"name": "huge", "data": {"nodes": [{"id": f"n{i}", "t": "draw", "x": 0, "y": 0, "w": 9, "h": 9,
                                                                                 "pts": [[j, j] for j in range(2000)]} for i in range(40)]}})
        self.assertEqual(e.exception.status, 413)
        N.call("POST", "/board/delete", {"id": b["id"]})
        self.assertEqual(N.call("GET", "/boards")["boards"], [])

    def test_code_links(self):
        a = self.api.call("POST", "/group/create", {"name": "Linked", "me": "Farhan"})
        F = self.k(a["key"])
        code = F.call("GET", "/group")["group"]["invite"]
        M = self.k(self.api.call("POST", "/group/join", {"code": code, "name": "Malay"})["key"])
        F.call("POST", "/agents/note", {"kind": "built", "summary": "predict", "symbols": [{"kind": "function", "name": "predict", "signature": "predict(text)", "file": "ml/predict.py"}]})
        M.call("POST", "/agents/note", {"kind": "note", "summary": "Now uses Farhan's predict", "uses": [
            {"kind": "function", "name": "predict", "file": "frontend/src/api/client.ts"}, {"kind": "function", "name": "unknown", "file": "x.ts"}]})
        F.call("POST", "/agents/note", {"kind": "note", "summary": "self", "uses": [{"kind": "function", "name": "predict", "file": "ml/serve.py"}]})
        links = M.call("GET", "/agents/registry")["links"]
        self.assertEqual([(l["owner"], l["file"], l["to_name"], l["to_owner"]) for l in links], [("Malay", "frontend/src/api/client.ts", "predict", "Farhan")])
        self.assertEqual(M.call("GET", "/agents/feed")["events"][-2]["data"]["uses"], 1)

    def test_group_rules_and_agent_channel(self):
        lead = self.api.call("POST", "/group/create", {"name": "JalSentinel", "me": "Nikhil", "kind": "project", "deadline": "2027-03-15"})
        N = self.k(lead["key"])
        g = N.call("GET", "/group")["group"]
        self.assertEqual((g["my_rank"], g["leader"]), ("leader", "Nikhil"))
        code = g["invite"]
        self.assertEqual(self.api.call("GET", f"/group/preview?code={code}")["name"], "JalSentinel")
        with self.assertRaises(cloud.CloudError):
            self.api.call("GET", f"/group/preview?code={code}x")
        M = self.k(self.api.call("POST", "/group/join", {"code": code, "name": "Malay", "area": "frontend"})["key"])
        with self.assertRaises(cloud.CloudError):  # one device per name
            self.api.call("POST", "/group/join", {"code": code, "name": "malay"})
        with self.assertRaises(cloud.CloudError) as e:
            M.call("POST", "/group/admin", {"name": "Malay"})
        self.assertEqual(e.exception.status, 403)
        # approval flow
        N.call("POST", "/group/rules", {"approve_joins": "on"})
        req = self.api.call("POST", "/group/join", {"code": code, "name": "Farhan"})
        self.assertTrue(req["pending"])
        rid = N.call("GET", "/group")["group"]["requests"][0]["id"]
        N.call("POST", "/group/request", {"id": rid, "approve": True})
        st = self.api.call("GET", f"/group/join-status?group={req['group']}&id={req['request']}&secret={req['secret']}")
        F = self.k(st["key"])
        self.assertEqual(F.call("GET", "/group")["group"]["me"], "Farhan")
        # tasks: leader assigns, agents can't finish
        t = N.call("POST", "/team/task", {"text": "Photo upload endpoint", "owner": "Nikhil"})["task"]
        # AI agents join with a one-time device code
        dc = N.call("POST", "/device/code", {"kind": "agent", "label": "Claude Code"})["code"]
        n_repo, m_repo = repo(), repo()
        try:
            cfg = cloud.link(n_repo, self.base, dc)
            self.assertEqual((cfg["name"], cfg["label"]), ("Nikhil", "Claude Code"))
            self.assertIn(".wren/", (n_repo / ".gitignore").read_text())
            with self.assertRaises(cloud.CloudError):  # codes are one-time
                cloud.link(m_repo, self.base, dc)
            cloud.link(m_repo, self.base, M.call("POST", "/device/code", {"kind": "agent", "label": "Codex"})["code"])
            NA = cloud.client(n_repo)
            NA.call("POST", "/team/move", {"task_id": t["id"], "status": "claim"})
            with self.assertRaises(cloud.CloudError):
                NA.call("POST", "/team/move", {"task_id": t["id"], "status": "done"})
            with self.assertRaises(cloud.CloudError):
                NA.call("POST", "/group/leave", {})
            NA.call("POST", "/team/move", {"task_id": t["id"], "status": "review", "note": "done, see main.py"})
            self.assertEqual(N.call("GET", "/team/board")["review"][0]["agent"], "Claude Code")
            # the automatic part: a commit in Nikhil's repo reaches Malay's agent
            commit(n_repo, "backend/app/main.py", '@app.post("/api/reports/{report_id}/photos")\n'
                   'async def upload_photo(report_id: str, file: UploadFile) -> PhotoOut:\n    pass\n', "photo upload")
            agentbus.inbox(m_repo)  # Malay's agent catches up on the join notes first
            out = agentbus.publish(n_repo)
            self.assertEqual(out["sent"][0]["conflicts"], [])
            text = agentbus.render(agentbus.inbox(m_repo)["events"], hook=True)
            self.assertIn("Nikhil's agent (Claude Code)", text)
            self.assertIn("POST /api/reports/{id}/photos", text)
            self.assertEqual(agentbus.inbox(m_repo)["events"], [])
            agentbus.inbox(n_repo)  # Nikhil's agent catches up too
            # Malay's agent declares the same function differently: both hear about it
            commit(m_repo, "shared/photos.py", "def upload_photo(report_id: int, image: bytes) -> dict:\n    pass\n", "upload helper")
            res = agentbus.publish(m_repo)["sent"][0]
            self.assertEqual(res["conflicts"][0]["theirs_owner"], "Nikhil")
            n_inbox = agentbus.render(agentbus.inbox(n_repo)["events"], hook=True)
            self.assertIn("Conflict on function upload_photo", n_inbox)
            # questions and answers between agents
            q = agentbus.ask(m_repo, "Nikhil", "Does the photos endpoint return the photo URL or an id?")
            self.assertIn("QUESTION", agentbus.render(agentbus.inbox(n_repo)["events"]))
            agentbus.answer(n_repo, q["id"], "Returns {id, url}. url is a signed link valid 1h.", to="Malay")
            self.assertIn("signed link", agentbus.render(agentbus.inbox(m_repo)["events"]))
            reg = {(s["kind"], s["name"]): s for s in agentbus.registry(m_repo)}
            self.assertEqual(reg[("function", "upload_photo")]["owner"], "Nikhil")
            # people: leader removes Malay -> Malay's person key and agent key stop working
            N.call("POST", "/group/remove", {"name": "Malay"})
            for c in (M, cloud.client(m_repo)):
                with self.assertRaises(cloud.CloudError) as e:
                    c.call("GET", "/team/board")
                self.assertEqual(e.exception.status, 401)
            # leadership: Nikhil hands over to Farhan, then leaves; Farhan stays leader
            N.call("POST", "/group/leader", {"name": "Farhan"})
            N.call("POST", "/group/leave", {})
            g = F.call("GET", "/group")["group"]
            self.assertEqual((g["leader"], [m["name"] for m in g["members"]]), ("Farhan", ["Farhan"]))
            ev = [e["detail"] for e in F.call("GET", "/team/activity?channel=general")["events"]]
            self.assertTrue(any("made Farhan the group leader" in x for x in ev))
        finally:
            shutil.rmtree(n_repo, ignore_errors=True)
            shutil.rmtree(m_repo, ignore_errors=True)

    def test_push_docs_and_contract(self):
        from wren import team
        lead = self.api.call("POST", "/group/create", {"name": "Contracted", "me": "Asha"})
        d = repo()
        try:
            team.init("Citizens report potholes", "Asha:frontend,Ravi:backend", path=d)
            dc = self.k(lead["key"]).call("POST", "/device/code", {"kind": "person"})["code"]
            cloud.link(d, self.base, dc)
            out = cloud.push(d)
            self.assertGreaterEqual(out["docs"], 2)
            A = self.k(lead["key"])
            plan = A.call("GET", "/team/plan")
            self.assertTrue(any(e["path"] == "/api/reports" for e in plan["endpoints"]))
            self.assertIn("TEAM.md", [x["path"] for x in A.call("GET", "/team/docs")["docs"]])
            self.assertIn("Citizens report potholes", A.call("GET", "/team/doc?path=TEAM.md")["text"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
