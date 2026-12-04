"""Free research sources — no API keys. Each returns a list of Source dicts:
{kind, title, url, year, summary, signals{...}, origin}. Failures are reported, never raised."""
from __future__ import annotations

import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from wren import net

Fetch = net.fetch  # injectable for tests


def _q(s: str) -> str:
    return urllib.parse.quote_plus(s)


def _clip(s: str, n: int = 400) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def arxiv(query: str, n: int = 6, fetch=None):
    fetch = fetch or Fetch
    url = f"https://export.arxiv.org/api/query?search_query=all:{_q(query)}&max_results={n}&sortBy=relevance"
    root = ET.fromstring(fetch(url))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        pub = (e.findtext("a:published", "", ns) or "")[:4]
        out.append({
            "kind": "paper", "origin": "arXiv",
            "title": _clip(e.findtext("a:title", "", ns), 200),
            "url": (e.findtext("a:id", "", ns) or "").strip(),
            "year": int(pub) if pub.isdigit() else None,
            "summary": _clip(e.findtext("a:summary", "", ns)),
            "signals": {"peer_reviewed": False, "citations": None},
        })
    return out


def _openalex_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    words = sorted(((pos, w) for w, ps in inv.items() for pos in ps))
    return " ".join(w for _, w in words)


def openalex(query: str, n: int = 6, fetch=None):
    fetch = fetch or Fetch
    import json
    url = f"https://api.openalex.org/works?search={_q(query)}&per-page={n}&sort=relevance_score:desc"
    d = json.loads(fetch(url))
    out = []
    for w in d.get("results", []):
        venue = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
        out.append({
            "kind": "paper", "origin": "OpenAlex",
            "title": _clip(w.get("display_name") or "", 200),
            "url": w.get("doi") or w.get("id"),
            "year": w.get("publication_year"),
            "summary": _clip(_openalex_abstract(w.get("abstract_inverted_index"))),
            "signals": {"citations": w.get("cited_by_count", 0), "venue": venue,
                        "peer_reviewed": w.get("type") in ("article", "proceedings-article") and bool(venue)},
        })
    return out


def semantic_scholar(query: str, n: int = 6, fetch=None):
    fetch = fetch or Fetch
    import json
    fields = "title,year,abstract,citationCount,venue,url,publicationTypes"
    url = f"https://api.semanticscholar.org/graph/v1/paper/search?query={_q(query)}&limit={n}&fields={fields}"
    d = json.loads(fetch(url))
    out = []
    for p in d.get("data", []) or []:
        out.append({
            "kind": "paper", "origin": "Semantic Scholar",
            "title": _clip(p.get("title") or "", 200), "url": p.get("url"),
            "year": p.get("year"), "summary": _clip(p.get("abstract") or ""),
            "signals": {"citations": p.get("citationCount", 0), "venue": p.get("venue") or None,
                        "peer_reviewed": bool(p.get("venue"))},
        })
    return out


def github(query: str, n: int = 8, fetch=None):
    fetch = fetch or Fetch
    import json
    url = f"https://api.github.com/search/repositories?q={_q(query)}&sort=stars&order=desc&per_page={n}"
    d = json.loads(fetch(url, headers={"Accept": "application/vnd.github+json"}))
    out = []
    for r in d.get("items", []):
        out.append({
            "kind": "repo", "origin": "GitHub",
            "title": r.get("full_name"), "url": r.get("html_url"),
            "year": int((r.get("pushed_at") or "0000")[:4]) or None,
            "summary": _clip(r.get("description") or ""),
            "signals": {"stars": r.get("stargazers_count", 0), "pushed_at": r.get("pushed_at"),
                        "archived": r.get("archived", False),
                        "license": (r.get("license") or {}).get("spdx_id"),
                        "open_issues": r.get("open_issues_count", 0)},
        })
    return out


def hackernews(query: str, n: int = 6, fetch=None):
    fetch = fetch or Fetch
    import json
    url = f"https://hn.algolia.com/api/v1/search?query={_q(query)}&tags=story&hitsPerPage={n}"
    d = json.loads(fetch(url))
    out = []
    for h in d.get("hits", []):
        oid = h.get("objectID")
        out.append({
            "kind": "discussion", "origin": "Hacker News",
            "title": _clip(h.get("title") or "", 200),
            "url": f"https://news.ycombinator.com/item?id={oid}",
            "year": int((h.get("created_at") or "0000")[:4]) or None,
            "summary": _clip(h.get("url") or ""),
            "signals": {"points": h.get("points", 0), "comments": h.get("num_comments", 0)},
        })
    return out


def devpost(query: str, n: int = 6, fetch=None):
    """Past hackathon projects on the topic — what competitors already built."""
    fetch = fetch or Fetch
    import json
    url = f"https://devpost.com/software/search?query={_q(query)}"
    d = json.loads(fetch(url, headers={"Accept": "application/json"}))
    out = []
    for s in (d.get("software") or [])[:n]:
        out.append({
            "kind": "hackathon-project", "origin": "Devpost",
            "title": _clip(s.get("name") or "", 200), "url": s.get("url"),
            "year": None, "summary": _clip(s.get("tagline") or ""),
            "signals": {"likes": s.get("like_count", 0), "winner": bool(s.get("winner"))},
        })
    return out


ALL = {
    "arxiv": arxiv, "openalex": openalex, "semantic_scholar": semantic_scholar,
    "github": github, "hackernews": hackernews, "devpost": devpost,
}


def search_all(query: str, which=None, fetch=None) -> tuple[list[dict], list[str]]:
    results, errors = [], []
    seen = set()
    for name in which or ALL:
        try:
            for s in ALL[name](query, fetch=fetch):
                key = (s.get("title") or "").lower()[:80]
                if key and key not in seen:
                    seen.add(key)
                    results.append(s)
        except Exception as e:  # noqa: BLE001 — one dead source must not kill research
            errors.append(f"{name}: {str(e)[:160]}")
    return results, errors


def now_year() -> int:
    return datetime.now(timezone.utc).year
