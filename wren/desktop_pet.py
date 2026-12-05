"""Mishti on your desktop (Tk, ships with Python).

  • walks along the taskbar, sits, grooms, stretches, naps, meows
  • hops onto the top edge of the window you're using (Windows) and falls off when it moves
  • drag it by the scruff, throw it, watch it land
  • pet it (move the mouse back and forth over it) → hearts
  • right-click → Play: laser pointer, yarn ball or toy mouse; Size; Chat; Hide; Quit
  • double-click → Wren chat bubble (ask, research, Prompt Pro, review, voice)
  • reacts to Wren: works on a laptop while Wren thinks, celebrates finished research and
    passing tests (`wren test`), sulks when tests fail, nudges you in the final hour, naps when idle
"""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

from wren import config, winapi
from wren.mascot_model import Mood
from wren.pet import SHEET, Ledge, Pet

KEY = "#010203"
SHEET_PNG = Path(__file__).parent / "data" / "cat" / "sheet.png"
FX_INDEX = {k[3:]: v[0]["i"] for k, v in SHEET["animations"].items() if k.startswith("fx_")}


def run(project=None, quit_after_ms: int | None = None, client=None, script=None):
    try:
        import tkinter as tk
    except ImportError:
        raise SystemExit("Mishti needs Tk. On Windows/macOS it ships with python.org Python; on Linux: sudo apt install python3-tk")
    from wren.mascot import build_chat_panel, ensure_engine

    cfg = config.load()
    accent = cfg["mascot"].get("accent", "#F2A541")
    scale = max(2, min(6, int(cfg["mascot"].get("pixel_scale", 3))))
    client = client or ensure_engine(project)

    root = tk.Tk()
    root.withdraw()
    errors: list[str] = []
    root.report_callback_exception = lambda *exc: errors.append(repr(exc[1]))

    sheet = tk.PhotoImage(file=str(SHEET_PNG))
    FW, FH = SHEET["frame"]
    cache: dict[tuple[int, int, int], tk.PhotoImage] = {}

    def sprite(i: int, facing: int, s: int) -> tk.PhotoImage:
        key = (i, facing, s)
        if key not in cache:
            img = tk.PhotoImage(width=FW * s, height=FH * s)
            row = 0 if facing >= 0 else FH
            img.tk.call(img, "copy", sheet, "-from", i * FW, row, i * FW + FW, row + FH, "-zoom", s, s)
            cache[key] = img
        return cache[key]

    def make_window(w, h):
        win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        bg = KEY
        if winapi.IS_WIN:
            win.attributes("-transparentcolor", KEY)
        elif sys.platform == "darwin":
            win.attributes("-transparent", True)
            bg = "systemTransparent"
        else:
            bg = "#1c1c1c"
        cv = tk.Canvas(win, width=w, height=h, bg=bg, highlightthickness=0, bd=0)
        cv.pack()
        return win, cv

    head = 18  # px of headroom (in sprite pixels) for hearts / zzz above Mishti
    pet = Pet(scale=scale)
    W, H = pet.size
    win, cv = make_window(W, H + head * scale)

    area = winapi.work_area((root.winfo_screenwidth(), root.winfo_screenheight()))
    pet.x = (area[0] + area[2]) / 2
    pet.y = area[1] + 40
    toy_win, toy_cv = make_window(FW * scale, FH * scale)
    toy_win.withdraw()
    laser_win, laser_cv = make_window(FW * scale, FH * scale)
    laser_win.withdraw()
    winapi.click_through(laser_win)

    state = {"panel": None, "busy": False, "events": [], "hack": None, "label": "", "mood_override": None,
             "press": None, "dragging": False, "toy_drag": None, "last": time.time(), "quit": False}
    mood = Mood()

    # ---------------- engine polling (moods, clock, `wren test` results)
    def poll():
        def work():
            try:
                s = client.call("GET", "/status", timeout=5)
                state["hack"] = s.get("hack")
                state["events"] = s.get("events", [])
                hk = state["hack"]
                state["label"] = f"⏱ {hk['left']}" if hk else ""
                now = time.time()
                recent = [e for e in state["events"] if now - e["t"] < 4]
                state["working"] = any(e["kind"] == "research" for e in recent)
                for e in recent:  # pushed moods (wren test, wren mood)
                    if e["kind"] == "mood":
                        st, _, secs = e["msg"].partition(":")
                        state["mood_override"] = (st, now + float(secs or 4))
            except Exception:  # noqa: BLE001
                state["label"] = ""
        threading.Thread(target=work, daemon=True).start()
        if not state["quit"]:
            state["after_poll"] = root.after(2500, poll)

    # ---------------- input
    def on_press(e):
        state["press"] = (e.x_root, e.y_root, time.time())
        state["dragging"] = False

    def on_motion(e):
        p = state["press"]
        if not p:
            return
        if not state["dragging"] and (abs(e.x_root - p[0]) + abs(e.y_root - p[1])) > 5:
            state["dragging"] = True
            pet.grab(e.x_root, e.y_root)
        if state["dragging"]:
            pet.drag(e.x_root, e.y_root, time.time())

    def on_release(e):
        if state["dragging"]:
            pet.release()
        elif state["press"]:
            x, y, t = state["press"]
            root.after(260, lambda: (pet.poke(), open_menu(x, y)) if state.get("dbl_at", 0) < t else None)
        state["press"] = None
        state["dragging"] = False

    def on_double(_e):
        state["dbl_at"] = time.time()
        toggle_panel()

    toggle_panel = build_chat_panel(tk, root, client, accent, state,
                                    lambda: (win.winfo_x(), win.winfo_y(), W))

    def set_play(mode):
        pet.set_play(None if pet.play == mode else mode, area)
        if pet.play in ("yarn", "mouse"):
            toy_win.deiconify()
        else:
            toy_win.withdraw()
        if pet.play == "laser":
            laser_win.deiconify()
        else:
            laser_win.withdraw()

    def set_size(s):
        nonlocal W, H
        pet.scale = s
        W, H = pet.size
        cv.config(width=W, height=H + head * s)
        toy_cv.config(width=FW * s, height=FH * s)
        laser_cv.config(width=FW * s, height=FH * s)
        c = config.load()
        c["mascot"]["pixel_scale"] = s
        config.save(c)

    # ---------------- Mishti's menu: click the cat → small box of things you need, "Let's play" last
    import webbrowser

    def dashboard():
        webbrowser.open(f"{client.base}/hud?token={client.token}")

    def bg_call(path, body=None):
        threading.Thread(target=lambda: client.call("POST", path, body or {}, timeout=30), daemon=True).start()

    STYLE = dict(tearoff=0, bg="#1b1b1f", fg="#f2f2f2", activebackground=accent, activeforeground="#1c1c1c",
                 bd=0, font=("Segoe UI", 10))
    menu = tk.Menu(root, **STYLE)
    play = tk.Menu(menu, **STYLE)
    play.add_command(label="🔴  Laser pointer (follows your mouse)", command=lambda: set_play("laser"))
    play.add_command(label="🧶  Yarn ball (drag & throw it)", command=lambda: set_play("yarn"))
    play.add_command(label="🐭  Toy mouse", command=lambda: set_play("mouse"))
    play.add_command(label="🐟  Feed a treat", command=lambda: (pet.set("happy", 2.0), pet.fx.append(("heart", pet.x, pet.y - 34 * pet.scale, 1.4))))
    play.add_command(label="😴  Nap time", command=lambda: pet.set("sleep", 30))
    play.add_separator()
    play.add_command(label="Stop playing", command=lambda: set_play(None) if pet.play else None)
    more = tk.Menu(menu, **STYLE)
    sizes = tk.Menu(more, **STYLE)
    for s in (2, 3, 4, 5, 6):
        sizes.add_command(label=f"{s}×", command=lambda s=s: set_size(s))
    more.add_cascade(label="Size", menu=sizes)
    more.add_command(label="Re-index second brain", command=lambda: bg_call("/index", {"force": True}))
    more.add_command(label="Hide 10 minutes", command=lambda: (win.withdraw(), root.after(600000, win.deiconify)))
    more.add_command(label="Quit Mishti", command=lambda: quit_all())

    menu.add_command(label="💬  Open chatbot", command=lambda: toggle_panel("ask"))
    menu.add_command(label="🔬  Deep research (100+ papers)", command=lambda: toggle_panel("research"))
    menu.add_command(label="🏆  Pick the winning idea", command=lambda: toggle_panel("decide"))
    menu.add_command(label="✨  Prompt Pro", command=lambda: toggle_panel("prompt"))
    menu.add_command(label="🛡  Review my code", command=lambda: toggle_panel("review"))
    menu.add_command(label="👥  Team check (conflicts & contracts)", command=lambda: toggle_panel("team"))
    menu.add_command(label="🩻  Tech-debt scan (DebtSight)", command=lambda: toggle_panel("debt"))
    menu.add_command(label="📊  Open dashboard", command=dashboard)
    menu.add_cascade(label="⚙  More", menu=more)
    menu.add_separator()
    menu.add_cascade(label="🐾  Let's play", menu=play)

    def open_menu(x, y):
        state["menus_opened"] = state.get("menus_opened", 0) + 1
        if script:  # scripted/CI run: a native popup is modal on Windows and would freeze the loop
            return
        try:
            menu.tk_popup(int(x), int(y) - 10)
        finally:
            menu.grab_release()
    state["open_menu"] = open_menu

    for w in (cv,):
        w.bind("<ButtonPress-1>", on_press)
        w.bind("<B1-Motion>", on_motion)
        w.bind("<ButtonRelease-1>", on_release)
        w.bind("<Double-Button-1>", on_double)
        w.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
        w.bind("<Button-2>", lambda e: menu.tk_popup(e.x_root, e.y_root))

    # toy: drag & throw
    def toy_press(e):
        if pet.toy:
            pet.toy.held = True
            state["toy_drag"] = [(e.x_root, e.y_root, time.time())]

    def toy_motion(e):
        if pet.toy and pet.toy.held:
            pet.toy.x, pet.toy.y = e.x_root, e.y_root + 4 * pet.scale
            state["toy_drag"] = (state["toy_drag"] + [(e.x_root, e.y_root, time.time())])[-5:]

    def toy_release(_e):
        if pet.toy and pet.toy.held:
            h = state["toy_drag"]
            dt = max(1e-3, h[-1][2] - h[0][2])
            pet.toy.vx = max(-1800, min(1800, (h[-1][0] - h[0][0]) / dt)) if len(h) > 1 else 0
            pet.toy.vy = max(-1800, min(1800, (h[-1][1] - h[0][1]) / dt)) if len(h) > 1 else 0
            pet.toy.held = False

    toy_cv.bind("<ButtonPress-1>", toy_press)
    toy_cv.bind("<B1-Motion>", toy_motion)
    toy_cv.bind("<ButtonRelease-1>", toy_release)

    # ---------------- main loop
    def tick():
        if state["quit"]:
            return
        now = time.time()
        dt = now - state["last"]
        state["last"] = now
        nonlocal area
        area = winapi.work_area((root.winfo_screenwidth(), root.winfo_screenheight()))
        ledges = [Ledge(area[0], area[2], area[3], "floor")]
        top = winapi.active_window_top(area)
        if top:
            ledges.append(Ledge(top[0], top[1], top[2], "window"))
        px, py = root.winfo_pointerxy()
        feeling, _ = mood.update(now, busy=state["busy"] or state.get("working", False), events=state["events"],
                                 hack=state["hack"], pointer=(px, py), center=(pet.x, pet.y))
        ov = state["mood_override"]
        if ov and now < ov[1]:
            feeling = ov[0]
        if script:  # CI/demo hook: scripted interactions
            script(pet, now, ledges, area)
        pet.hover(px, py, now)
        pet.step(dt, ledges, area, pointer=(px, py), mood=feeling)

        # draw Mishti
        _, idx, facing = pet.frame()
        cv.delete("all")
        cv.create_image(0, head * pet.scale, image=sprite(idx, facing, pet.scale), anchor="nw")
        for kind, fx_x, fx_y, life in pet.fx:
            if kind in FX_INDEX:
                lx = fx_x - (pet.x - W / 2) - FW * pet.scale / 2
                ly = fx_y - (pet.y - SHEET["ground"] * pet.scale - head * pet.scale) - FH * pet.scale / 2
                cv.create_image(lx, ly, image=sprite(FX_INDEX[kind], 1, max(2, pet.scale - 1)), anchor="nw")
        if state["label"]:
            cv.create_text(W / 2, head * pet.scale * 0.35, text=state["label"], fill=accent,
                           font=("Segoe UI", max(8, 3 * pet.scale), "bold"))
        wx = int(pet.x - W / 2)
        wy = int(pet.y - SHEET["ground"] * pet.scale - head * pet.scale)
        win.geometry(f"+{wx}+{wy}")

        # toys
        if pet.play in ("yarn", "mouse") and pet.toy:
            toy_cv.delete("all")
            toy_cv.create_image(0, 0, image=sprite(FX_INDEX[pet.toy.kind], 1, pet.scale), anchor="nw")
            toy_win.geometry(f"+{int(pet.toy.x - FW * pet.scale / 2)}+{int(pet.toy.y - SHEET['ground'] * pet.scale)}")
        if pet.play == "laser":
            laser_cv.delete("all")
            laser_cv.create_image(0, 0, image=sprite(FX_INDEX["laser"], 1, pet.scale), anchor="nw")
            off = 0 if winapi.IS_WIN else 14  # click-through on Windows; offset elsewhere so clicks still work
            laser_win.geometry(f"+{int(px - FW * pet.scale / 2 + off)}+{int(py - 20 * pet.scale + off)}")
        state["after_tick"] = root.after(16, tick)

    def quit_all():
        state["quit"] = True
        for k in ("after_tick", "after_poll"):
            if state.get(k):
                try:
                    root.after_cancel(state[k])
                except Exception:  # noqa: BLE001
                    pass
        root.destroy()

    win.deiconify()
    poll()
    tick()
    if quit_after_ms:
        root.after(quit_after_ms, quit_all)
    root.mainloop()
    # Free every Tk image here, on the main thread. If they are garbage-collected later from a worker thread
    # (e.g. deep research's thread pool), Tcl on Windows aborts the whole process.
    import gc
    result = {"errors": errors, "hearts": pet.hearts, "state": pet.state, "menus_opened": state.get("menus_opened", 0)}
    cache.clear()
    sheet = None  # noqa: F841 — drop the last reference to the sprite sheet image
    gc.collect()
    return result
