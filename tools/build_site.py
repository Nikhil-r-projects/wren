"""Build the static product site (site/) from site/_src. Injects the mascot JSON and specialist list
(the same data the app uses), counts, and a build-time "last updated" date. GitHub Pages: serve /site."""
import datetime
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wren import library  # noqa: E402
from wren.mascot_model import animated_svg, badge_svg, svg  # noqa: E402,F401
from wren import pixelcat  # noqa: E402

SRC, OUT = ROOT / "site" / "_src", ROOT / "site"

HEAD = """<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<meta name="theme-color" content="#121212">
<meta property="og:title" content="Wren — hackathon co-pilot"><meta property="og:image" content="assets/social-card.png"><meta name="twitter:card" content="summary_large_image"><meta property="og:description" content="Research, reality-check, plan, pitch and build — free and open source.">
<link rel="stylesheet" href="assets/style.css">
<script>try{const t=localStorage.getItem("wren-theme");if(t)document.documentElement.dataset.theme=t}catch(e){}</script>"""

HEADER = """<a class="skip" href="#main">Skip to content</a>
<div id="progress" aria-hidden="true"></div>
<div class="loader" aria-hidden="true">__LOGO__</div>
<header class="top"><div class="bar">
  <a class="logo" href="index.html" aria-label="Wren home">__LOGO__<span>Wren</span></a>
  <button class="icon-btn" id="menuBtn" aria-expanded="false" aria-controls="nav">☰ Menu</button>
  <nav class="links" id="nav" aria-label="Main">
    <a href="index.html">Story</a><a href="features.html#how">How it works</a><a href="features.html#features">Features</a><a href="features.html#install">Install</a>
    <a href="features.html#faq">FAQ</a><a href="play.html">Play with Mishti</a><a href="customize.html">Customize</a>
    <a href="https://github.com/Nikhil-r-projects/wren">GitHub</a>
    <div class="search" role="search"><input id="q" type="search" placeholder="Search…" aria-label="Search the site"><div class="results" id="results"></div></div>
    <button class="icon-btn" id="themeBtn" type="button">☾ Dark</button>
  </nav>
</div></header>"""

FOOTER = """<footer><div class="bar">
  <span>© <span class="year"></span> Wren contributors · MIT licensed</span>
  <span style="margin-left:auto">Last updated __UPDATED__</span>
  <a href="https://github.com/Nikhil-r-projects/wren/issues">Report an issue</a>
</div></footer>
<a class="fab" href="https://github.com/Nikhil-r-projects/wren/issues/new" aria-label="Contact the Wren team: open a GitHub issue">💬 Talk to us</a>
<button class="icon-btn" id="toTop" type="button" aria-label="Back to top">↑ Top</button>
<div class="toast" role="status" aria-live="polite"></div>
<script>window.WREN_MASCOTS=__MASCOTS__;window.WREN_SPECIALISTS=__SPECIALISTS__;window.WREN_CAT=__CAT__;window.MISHTI_SVG=__MISHTISVG__;</script>
<script src="assets/mascot.js"></script>
<script src="assets/pet.js"></script>
<script src="assets/site.js"></script>"""

NOT_FOUND = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Page not found — Wren</title><meta name="description" content="This page doesn't exist.">__HEAD__</head><body>__HEADER__
<main id="main"><section style="text-align:center"><div style="width:160px;margin:auto">__MISHTI__</div>
<h1>Lost? Even owls get lost.</h1><p class="lede" style="margin:auto">That page doesn't exist.</p>
<div class="cta" style="justify-content:center"><a class="btn primary" href="index.html">Back home</a></div></section></main>__FOOTER__</body></html>"""


def build():
    (OUT / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copy(SRC / "style.css", OUT / "assets" / "style.css")
    shutil.copy(SRC / "site.js", OUT / "assets" / "site.js")
    shutil.copy(SRC / "mascot.js", OUT / "assets" / "mascot.js")
    shutil.copy(SRC / "pet.js", OUT / "assets" / "pet.js")
    shutil.copy(SRC / "mishti.js", OUT / "assets" / "mishti.js")
    (OUT / "assets" / "cat").mkdir(exist_ok=True)
    shutil.copy(ROOT / "wren" / "data" / "cat" / "sheet.png", OUT / "assets" / "cat" / "sheet.png")
    (OUT / "assets" / "favicon.svg").write_text(pixelcat.favicon_svg(), encoding="utf-8")
    (OUT / "assets" / "mishti-animated.svg").write_text(pixelcat.logo_svg(256), encoding="utf-8")
    shutil.copy(ROOT / "docs" / "assets" / "social-card.png", OUT / "assets" / "social-card.png")
    (OUT / "assets" / "wren-animated.svg").write_text(animated_svg("wren", "#F2A541", 256), encoding="utf-8")
    mascots = (ROOT / "wren" / "data" / "mascots.json").read_text(encoding="utf-8")
    specs = json.dumps([{"id": p["id"], "category": p["category"], "line": p["lines"][0].lstrip("- ")}
                        for p in library.playbooks()])
    logo = pixelcat.logo_svg(34).replace("<svg ", '<svg aria-hidden="true" ', 1)
    sub = {
        "__HEAD__": HEAD, "__HEADER__": HEADER, "__FOOTER__": FOOTER, "__LOGO__": logo,
        "__MISHTI__": pixelcat.logo_svg(160), "__MISHTISVG__": json.dumps(pixelcat.logo_svg(90, animated=False)),
        "__MASCOTS__": json.dumps(json.loads(mascots)), "__SPECIALISTS__": specs,
        "__UPDATED__": datetime.date.today().isoformat(),
        "__CAT__": (ROOT / "wren" / "data" / "cat" / "sheet.json").read_text(encoding="utf-8").replace("\n", ""),
        "/*__STORY_ENGINE__*/": (SRC / "story_engine.js").read_text(encoding="utf-8"),
        "__COUNT_SPECIALISTS__": str(len(library.playbooks())), "__COUNT_REALITY__": str(len(library.realities())),
    }

    def fill(text):
        for _ in range(3):  # nested placeholders (header contains __LOGO__)
            for k, v in sub.items():
                text = text.replace(k, v)
        return text

    for name in ("features.html", "customize.html", "play.html"):
        (OUT / name).write_text(fill((SRC / name).read_text(encoding="utf-8")), encoding="utf-8")
    # the scroll story is the homepage
    (OUT / "index.html").write_text(fill((SRC / "story.html").read_text(encoding="utf-8")), encoding="utf-8")
    (OUT / "404.html").write_text(fill(NOT_FOUND), encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    return OUT


if __name__ == "__main__":
    print(build())
