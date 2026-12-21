"""Build the hosted Wren web app: the same app as `wren app`, pointed at the online API.

    python tools/build_cloud.py https://<project>.supabase.co/functions/v1/wren [out_dir]

Writes out_dir (default cloud/web): the app files, config.js / config.json with the API address, and vercel.json
with security headers. Deploy that folder as a static site (Vercel, Netlify or GitHub Pages all work).
"""
import json
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def build(api: str, out: Path) -> Path:
    api = api.rstrip("/")
    origin = "{0.scheme}://{0.netloc}".format(urlparse(api))
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "wren" / "data" / "app", out)
    import subprocess
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    install = "git+https://github.com/Nikhil-r-projects/wren" + (f"@{branch}" if branch and branch not in ("main", "HEAD") else "")
    (out / "config.js").write_text(f"window.WREN_CONFIG = {json.dumps({'api': api, 'install': install})};\n", encoding="utf-8")
    (out / "config.json").write_text(json.dumps({"api": api, "app": "wren"}) + "\n", encoding="utf-8")
    csp = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
           f"connect-src 'self' {origin}; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    (out / "vercel.json").write_text(json.dumps({"headers": [
        {"source": "/(.*)", "headers": [{"key": "Content-Security-Policy", "value": csp}, {"key": "Referrer-Policy", "value": "no-referrer"},
                                        {"key": "X-Content-Type-Options", "value": "nosniff"}, {"key": "Permissions-Policy", "value": "camera=(), microphone=(), geolocation=()"}]},
        {"source": "/config.json", "headers": [{"key": "Access-Control-Allow-Origin", "value": "*"}, {"key": "Cache-Control", "value": "no-cache"}]},
        {"source": "/(sw.js|config.js)", "headers": [{"key": "Cache-Control", "value": "no-cache"}]}]}, indent=2) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    print(build(sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "cloud" / "web"))
