"""Floating desktop mascot (Tk, ships with Python). Stays on top of every app, can be
dragged anywhere, idles cutely, shows a 'thinking' animation while Wren works, and opens a
chat bubble on click. Right-click for the menu. Talks to the local engine (starts it if needed)."""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.request
import webbrowser

from wren import config
from wren.mascot_model import Mood, corner_position, pose, render_shapes

KEY = "#010203"  # transparent key colour (Windows)


class Client:
    def __init__(self, port: int, token: str):
        self.base, self.token = f"http://127.0.0.1:{port}", token

    def call(self, method: str, path: str, body: dict | None = None, timeout: float = 600):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "X-Wren-Token": self.token})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}

    def alive(self) -> bool:
        try:
            with urllib.request.urlopen(self.base + "/health", timeout=1):
                return True
        except Exception:  # noqa: BLE001
            return False


def ensure_engine(project=None) -> Client:
    cfg = config.load()
    cl = Client(int(cfg.get("port", 7373)), config.token())
    if not cl.alive():
        from wren.server import serve
        srv = serve(project, quiet=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        for _ in range(20):
            if cl.alive():
                break
            time.sleep(0.1)
    return cl



def build_chat_panel(tk, root, client, accent, state, anchor):
    """Chat bubble shared by the vector mascot and Mishti the pixel cat.
    anchor() -> (x, y, width) of the mascot window; state needs keys panel/busy."""
    def toggle_panel(mode=None):
        """mode: None/'ask' | 'research' | 'prompt' | 'review' | 'decide' | 'team' — Enter runs that action."""
        sw = root.winfo_screenwidth()
        ax, ay, size = anchor()
        if state["panel"] is not None and state["panel"].winfo_exists():
            state["panel"].destroy()
            state["panel"] = None
            if mode is None:
                return
        pw, ph = 380, 420
        px = max(8, min(sw - pw - 8, ax + size - pw))
        py = max(8, ay - ph - 8)
        top = tk.Toplevel(root)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.geometry(f"{pw}x{ph}+{px}+{py}")
        top.configure(bg="#161616")
        state["panel"] = top
        hdr = tk.Frame(top, bg="#161616")
        hdr.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(hdr, text="Wren", fg=accent, bg="#161616", font=("Segoe UI", 12, "bold")).pack(side="left")
        tk.Button(hdr, text="✕", command=toggle_panel, bg="#161616", fg="#aaa", bd=0, activebackground="#222").pack(side="right")
        out = tk.Text(top, wrap="word", bg="#1f1f1f", fg="#ececec", bd=0, padx=8, pady=8,
                      font=("Segoe UI", 10), height=14, insertbackground="#ececec")
        out.pack(fill="both", expand=True, padx=10)
        refs_bar = tk.Frame(top, bg="#161616")
        refs_bar.pack(fill="x", padx=10)
        entry = tk.Entry(top, bg="#232323", fg="#ececec", insertbackground="#ececec", bd=0, font=("Segoe UI", 11))
        entry.pack(fill="x", padx=10, pady=6, ipady=6)
        entry.focus_set()
        btns = tk.Frame(top, bg="#161616")
        btns.pack(fill="x", padx=10, pady=(0, 10))

        def show(text, refs=()):
            out.delete("1.0", "end")
            out.insert("end", text)
            for w in refs_bar.winfo_children():
                w.destroy()
            for r in list(refs)[:4]:
                tk.Button(refs_bar, text=f"Show me · {r['label']}", bg="#161616", fg=accent, bd=1, relief="solid",
                          command=lambda r=r: threading.Thread(target=lambda: client.call("POST", "/reveal", r), daemon=True).start()
                          ).pack(side="left", padx=(0, 4), pady=2)

        def run_bg(fn):
            state["busy"] = True
            show("Thinking…")

            def work():
                try:
                    text, refs = fn()
                except Exception as e:  # noqa: BLE001
                    text, refs = f"⚠ {e}", []
                state["busy"] = False
                root.after(0, lambda: show(text, refs))
            threading.Thread(target=work, daemon=True).start()

        def ask(_e=None):
            q = entry.get().strip()
            if not q:
                return
            entry.delete(0, "end")
            run_bg(lambda: (lambda r: (r["answer"], r["refs"]))(client.call("POST", "/ask", {"question": q})))

        def research():
            q = entry.get().strip()
            if not q:
                return show("Type a problem statement or track first, then press Research.")
            entry.delete(0, "end")

            def go():
                job = client.call("POST", "/research", {"topic": q})["job"]
                while True:
                    j = client.call("GET", f"/jobs/{job}", timeout=10)
                    if j["status"] != "running":
                        return (j.get("markdown") or j.get("error", "?"))[:6000] + f"\n\nSaved: {j.get('report', '')}", []
                    root.after(0, lambda s=j["stage"]: show(f"Researching… {s}"))
                    time.sleep(1.5)
            run_bg(go)

        def prompt():
            q = entry.get().strip()
            if q:
                run_bg(lambda: (client.call("POST", "/prompt", {"description": q})["prompt"], []))

        def review():
            run_bg(lambda: (lambda r: (r["markdown"][:6000], [
                {"file": f["file"], "line": f["line"], "label": f"{f['file'].split('/')[-1]}:{f['line']}"} for f in r["builtin"][:4]
            ]))(client.call("POST", "/review", {})))

        def decide():
            q = entry.get().strip()
            if not q:
                return show("Paste 2+ ideas separated by ';' (or one problem statement) and press Enter.")
            entry.delete(0, "end")
            run_bg(lambda: (client.call("POST", "/decide", {"ideas": q}, timeout=600)["markdown"][:6000], []))

        def team():
            run_bg(lambda: (client.call("POST", "/team/check", {}, timeout=120)["markdown"][:6000], []))

        def debt():
            run_bg(lambda: (client.call("POST", "/debt", {}, timeout=300)["markdown"][:6000], []))

        actions = {"ask": ask, "research": lambda _e=None: research(), "prompt": lambda _e=None: prompt(),
                   "decide": lambda _e=None: decide()}
        entry.bind("<Return>", actions.get(mode or "ask", ask))
        for label, fn in (("Ask", ask), ("Research", research), ("Prompt Pro", prompt), ("Review", review),
                          ("🎤 Voice", lambda: webbrowser.open(f"{client.base}/hud?token={client.token}"))):
            tk.Button(btns, text=label, command=fn, bg=accent if label == "Ask" else "#232323",
                      fg="#1c1c1c" if label == "Ask" else "#ececec", bd=0, padx=8, pady=4).pack(side="left", padx=(0, 5))
        hints = {
            "research": "🔬 Deep research: paste the problem statement / track and press Enter.\n"
                        "I read 100+ papers and 50+ other sources, then give a decision brief with sources.",
            "prompt": "✨ Prompt Pro: describe the task you want an AI agent to do, press Enter.",
            "decide": "🏆 Pick the winner: paste your candidate ideas separated by ';' and press Enter.",
        }
        if mode == "review":
            review()
        elif mode == "team":
            team()
        elif mode == "debt":
            debt()
        else:
            show(hints.get(mode, "Hi, I'm Mishti! Ask me about your project, paste a problem statement and press "
                                 "Research, or describe a task for Prompt Pro."))

    return toggle_panel


def run(project=None, quit_after_ms: int | None = None, client=None):
    try:
        import tkinter as tk
        from tkinter import ttk  # noqa: F401
    except ImportError:
        raise SystemExit("The floating mascot needs Tk. On Windows/macOS it ships with python.org Python; "
                         "on Linux: sudo apt install python3-tk")
    cfg = config.load()
    m = cfg["mascot"]
    size, accent, name = m["size"], m["accent"], m["character"]
    client = client or ensure_engine(project)

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    bg = KEY
    if sys.platform.startswith("win"):
        root.attributes("-transparentcolor", KEY)
    elif sys.platform == "darwin":
        root.attributes("-transparent", True)
        bg = "systemTransparent"
    else:
        bg = "#1c1c1c"  # most Linux WMs can't do per-pixel transparency in Tk
    h_extra = 22
    cv = tk.Canvas(root, width=size, height=size + h_extra, bg=bg, highlightthickness=0, bd=0)
    cv.pack()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    x, y = corner_position(m.get("corner", "bottom-right"), sw, sh, size)
    root.geometry(f"{size}x{size + h_extra}+{x}+{y}")

    state = {"working": False, "busy": False, "label": "", "drag": None, "moved": False, "panel": None,
             "t0": time.time(), "events": [], "hack": None}
    mood = Mood()

    def draw():
        cv.delete("all")
        now = time.time()
        cx, cy = root.winfo_rootx() + size / 2, root.winfo_rooty() + size / 2
        feeling, look = mood.update(now, busy=state["busy"] or state["working"], events=state["events"],
                                    hack=state["hack"], pointer=root.winfo_pointerxy(), center=(cx, cy))
        p = pose(now - state["t0"], feeling, look, size)
        for s in render_shapes(name, accent, size, p):
            k = s["kind"]
            if k == "poly":
                cv.create_polygon(*s["points"], fill=s["fill"], outline="", smooth=s["smooth"], splinesteps=14)
            elif k == "stroke":
                cv.create_line(*s["points"], fill=s["fill"], width=s["width"], smooth=True, splinesteps=14,
                               capstyle="round", joinstyle="round")
            elif k == "dot":
                cv.create_oval(s["cx"] - s["r"], s["cy"] - s["r"], s["cx"] + s["r"], s["cy"] + s["r"], fill=s["fill"], outline="")
            elif k == "spark":
                x, y, r = s["cx"], s["cy"], s["r"]
                cv.create_polygon(x, y - r, x + r * .3, y - r * .3, x + r, y, x + r * .3, y + r * .3,
                                  x, y + r, x - r * .3, y + r * .3, x - r, y, x - r * .3, y - r * .3, fill=s["fill"], outline="")
            elif k == "text" and s.get("alpha", 1) > 0.2:
                cv.create_text(s["x"], s["y"], text=s["text"], fill=s["fill"], anchor="sw",
                               font=("Segoe UI", max(7, int(s["size"])), "bold"))
        if state["label"]:
            cv.create_text(size / 2, size + h_extra / 2, text=state["label"], fill=accent,
                           font=("Segoe UI", max(7, size // 11), "bold"))
        state["after_draw"] = root.after(40, draw)

    def poll():
        def work():
            try:
                s = client.call("GET", "/status", timeout=5)
                hk = s.get("hack")
                state["hack"] = hk
                state["events"] = s.get("events", [])
                state["label"] = f"⏱ {hk['left']}" if hk else ""
                recent = [e for e in state["events"] if time.time() - e["t"] < 4 and e["kind"] == "research"]
                state["working"] = bool(recent)
            except Exception:  # noqa: BLE001
                state["label"] = "offline"
        threading.Thread(target=work, daemon=True).start()
        state["after_poll"] = root.after(3000, poll)

    # ---- drag vs click ----
    def press(e):
        state["drag"] = (e.x_root - root.winfo_x(), e.y_root - root.winfo_y())
        state["moved"] = False

    def motion(e):
        if state["drag"]:
            dx, dy = state["drag"]
            root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")
            state["moved"] = True

    def release(_e):
        state["drag"] = None
        if not state["moved"]:
            toggle_panel()

    # ---- chat bubble ----
    toggle_panel = build_chat_panel(tk, root, client, accent, state, lambda: (root.winfo_x(), root.winfo_y(), size))

    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label="Open chat", command=toggle_panel)
    menu.add_command(label="Web panel (voice)", command=lambda: webbrowser.open(f"{client.base}/hud?token={client.token}"))
    menu.add_command(label="Hide 10 minutes", command=lambda: (root.withdraw(), root.after(600000, root.deiconify)))
    menu.add_separator()
    menu.add_command(label="Quit Wren mascot", command=root.destroy)

    cv.bind("<ButtonPress-1>", press)
    cv.bind("<B1-Motion>", motion)
    cv.bind("<ButtonRelease-1>", release)
    cv.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
    cv.bind("<Button-2>", lambda e: menu.tk_popup(e.x_root, e.y_root))  # macOS right-click
    draw()
    poll()
    if quit_after_ms:  # used by CI to prove the real window opens, animates and closes
        root.after(quit_after_ms // 2, toggle_panel)
        def _quit():
            for k in ("after_draw", "after_poll"):
                if state.get(k):
                    root.after_cancel(state[k])
            root.destroy()
        root.after(quit_after_ms, _quit)
    root.mainloop()
