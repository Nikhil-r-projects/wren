"""Deep research: read 100+ papers and 50+ other sources before answering, and make every claim traceable.

Pipeline (all free, no API keys):
  1. expand    — turn the topic into many focused queries (facets: survey, dataset, deployment, failure, cost …)
  2. gather    — page through scholarly indexes (OpenAlex, Semantic Scholar, Crossref, arXiv, Europe PMC, DBLP)
                 and practice sources (GitHub, Hacker News, Stack Exchange, Wikipedia, GDELT news, Devpost) in parallel
  3. dedupe    — merge the same work found in several indexes (DOI / normalised title), keep the best signals
  4. score     — credibility 0–100 with plain-words reasons; retracted work is vetoed to 0
  5. ledger    — pull claim sentences (numbers, outcomes, failures) out of abstracts and summaries, rank them
                 against the topic, and attach source id + credibility to every one
  6. coverage  — say honestly whether the 100-paper / 50-other targets were met, and which sources failed

The ledger is what every answer cites. Nothing in a brief is allowed to exist without a ledger row behind it.
"""
from __future__ import annotations

import json
import math
import re
import urllib.parse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from wren import net
from wren import sources as S
from wren.credibility import score

import threading
import time

# Per-host politeness, from each API's published 2026 limits (see docs/research-notes/free_research_apis.md).
HOST_GAP = {  # minimum seconds between requests to one host
    "export.arxiv.org": 3.1,        # arXiv: one request every 3 s, single connection
    "api.crossref.org": 0.34,       # polite pool (mailto): 3 req/s
    "api.semanticscholar.org": 1.1,  # anonymous pool is shared and often 429s
    "api.openalex.org": 0.12,       # 10 req/s without key
    "api.github.com": 2.0,          # search: 30/min authenticated, 10/min anonymous
    "api.stackexchange.com": 0.2,
    "dblp.org": 1.0,
}
_host_lock: dict[str, threading.Lock] = {}
_host_last: dict[str, float] = {}
_meta_lock = threading.Lock()


def polite(fetch):
    """Wrap a fetch so each host is called no faster than HOST_GAP allows (one connection per host)."""
    if fetch is not net.fetch:  # only the real network needs manners; fakes and caches run at full speed
        return fetch

    def wrapped(url, *a, **kw):
        host = urllib.parse.urlparse(url).netloc
        gap = HOST_GAP.get(host, 0.0)
        if gap <= 0:
            return fetch(url, *a, **kw)
        with _meta_lock:
            lock = _host_lock.setdefault(host, threading.Lock())
        with lock:
            wait = _host_last.get(host, 0) + gap - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                return fetch(url, *a, **kw)
            finally:
                _host_last[host] = time.monotonic()
    return wrapped


OPENALEX_KEY = ""  # free key from openalex.org raises the daily budget 10x; set via `wren config research.openalex_key`
PAPER_TARGET = 100
OTHER_TARGET = 50

FACETS = [
    "", "survey", "systematic review", "dataset", "benchmark evaluation", "real-world deployment",
    "user study", "adoption barriers", "failure", "cost", "low-resource", "India",
]

STOP = set("""a an the of for to in on and or with by at from as is are be this that these those it its into using use
based towards toward via about over under new novel approach system systems method methods study""".split())


def _q(s: str) -> str:
    return urllib.parse.quote_plus(s)


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (t or "").lower())[:90].strip()


def terms(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9\-]{2,}", (text or "").lower()) if w not in STOP]


# ---------------------------------------------------------------- 1. expand
def expand(topic: str, extra: list[str] | None = None, max_queries: int = 14) -> list[str]:
    """Many focused queries. Short queries recall more in OpenAlex/S2, so we also add the 2-3 key terms alone."""
    kws = [w for w, _ in Counter(terms(topic)).most_common(6)]
    core = " ".join(kws[:3]) or topic
    qs = [topic.strip()] if len(topic) < 120 else []
    qs += [f"{core} {f}".strip() for f in FACETS]
    if len(kws) >= 2:
        qs += [" ".join(kws[:2]), " ".join(kws[1:3])]
    qs += list(extra or [])
    seen, out = set(), []
    for q in qs:
        k = q.lower().strip()
        if k and k not in seen:
            seen.add(k)
            out.append(q)
    return out[:max_queries]


# ---------------------------------------------------------------- 2. sources (paged, keyless)
def _json(fetch, url, **kw):
    return json.loads(fetch(url, **kw) if kw else fetch(url))


def openalex(q, n=50, page=1, fetch=None):
    fetch = fetch or S.Fetch
    # 2026: OpenAlex bills searches against a free daily budget ($0.10/day without a key ≈ 100 searches),
    # max per_page 100. One page per query keeps a full deep run inside the free budget.
    url = (f"https://api.openalex.org/works?search={_q(q)}&per_page={min(n, 100)}&page={page}"
           + (f"&api_key={OPENALEX_KEY}" if OPENALEX_KEY else ""))
    out = []
    for w in _json(fetch, url).get("results", []):
        loc = (w.get("primary_location") or {})
        venue = (loc.get("source") or {}).get("display_name")
        out.append({
            "kind": "paper", "origin": "OpenAlex", "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower(),
            "title": S._clip(w.get("display_name") or "", 220), "url": w.get("doi") or w.get("id"),
            "year": w.get("publication_year"),
            "summary": S._clip(S._openalex_abstract(w.get("abstract_inverted_index")), 1400),
            "signals": {"citations": w.get("cited_by_count", 0), "venue": venue, "retracted": bool(w.get("is_retracted")),
                        "open_access": bool((w.get("open_access") or {}).get("is_oa")),
                        "peer_reviewed": w.get("type") in ("article", "proceedings-article", "book-chapter") and bool(venue)},
        })
    return out


def semantic_scholar(q, n=100, offset=0, fetch=None):
    fetch = fetch or S.Fetch
    fields = "title,year,abstract,citationCount,influentialCitationCount,venue,url,externalIds,publicationTypes,tldr"
    url = (f"https://api.semanticscholar.org/graph/v1/paper/search?query={_q(q)}&limit={min(n, 100)}"
           f"&offset={offset}&fields={fields}")
    out = []
    for p in _json(fetch, url).get("data", []) or []:
        tl = (p.get("tldr") or {}).get("text") or ""
        out.append({
            "kind": "paper", "origin": "Semantic Scholar", "doi": ((p.get("externalIds") or {}).get("DOI") or "").lower(),
            "title": S._clip(p.get("title") or "", 220), "url": p.get("url"), "year": p.get("year"),
            "summary": S._clip((tl + " " + (p.get("abstract") or "")).strip(), 1400),
            "signals": {"citations": p.get("citationCount"), "influential": p.get("influentialCitationCount"),
                        "venue": p.get("venue"),
                        "peer_reviewed": bool(p.get("venue")) and "JournalArticle" in (p.get("publicationTypes") or [])
                        or "Conference" in (p.get("publicationTypes") or [])},
        })
    return out


def crossref(q, n=50, offset=0, fetch=None):
    fetch = fetch or S.Fetch
    url = (f"https://api.crossref.org/works?query={_q(q)}&rows={min(n, 100)}&offset={offset}"
           f"&select=DOI,title,abstract,is-referenced-by-count,container-title,issued,type,update-to"
           f"&mailto=wren-copilot@users.noreply.github.com")
    out = []
    for it in (_json(fetch, url).get("message") or {}).get("items", []):
        title = (it.get("title") or [""])[0]
        year = ((it.get("issued") or {}).get("date-parts") or [[None]])[0][0]
        venue = (it.get("container-title") or [None])[0]
        upd = [u.get("type") for u in it.get("update-to") or []]
        out.append({
            "kind": "paper", "origin": "Crossref", "doi": (it.get("DOI") or "").lower(),
            "title": S._clip(title, 220), "url": f"https://doi.org/{it.get('DOI')}", "year": year,
            "summary": S._clip(re.sub(r"<[^>]+>", " ", it.get("abstract") or ""), 1400),
            "signals": {"citations": it.get("is-referenced-by-count", 0), "venue": venue,
                        "retracted": "retraction" in upd or title.lower().startswith("retracted"),
                        "peer_reviewed": it.get("type") in ("journal-article", "proceedings-article") and bool(venue)},
        })
    return out


def arxiv(q, n=50, start=0, fetch=None):
    fetch = fetch or S.Fetch
    import xml.etree.ElementTree as ET
    url = (f"https://export.arxiv.org/api/query?search_query=all:{_q(q)}&start={start}"
           f"&max_results={min(n, 100)}&sortBy=relevance")
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    out = []
    for e in ET.fromstring(fetch(url)).findall("a:entry", ns):
        pub = (e.findtext("a:published", "", ns) or "")[:4]
        doi = (e.findtext("x:doi", "", ns) or "").lower()
        out.append({
            "kind": "paper", "origin": "arXiv", "doi": doi,
            "title": S._clip(e.findtext("a:title", "", ns), 220), "url": (e.findtext("a:id", "", ns) or "").strip(),
            "year": int(pub) if pub.isdigit() else None, "summary": S._clip(e.findtext("a:summary", "", ns), 1400),
            "signals": {"peer_reviewed": bool(doi), "citations": None},
        })
    return out


def europepmc(q, n=50, fetch=None):
    fetch = fetch or S.Fetch
    url = (f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={_q(q)}&format=json"
           f"&pageSize={min(n, 100)}&resultType=core")
    out = []
    for r in ((_json(fetch, url).get("resultList") or {}).get("result") or []):
        out.append({
            "kind": "paper", "origin": "Europe PMC", "doi": (r.get("doi") or "").lower(),
            "title": S._clip(r.get("title") or "", 220),
            "url": f"https://doi.org/{r['doi']}" if r.get("doi") else f"https://europepmc.org/article/{r.get('source')}/{r.get('id')}",
            "year": int(r["pubYear"]) if str(r.get("pubYear", "")).isdigit() else None,
            "summary": S._clip(re.sub(r"<[^>]+>", " ", r.get("abstractText") or ""), 1400),
            "signals": {"citations": r.get("citedByCount", 0), "venue": (r.get("journalInfo") or {}).get("journal", {}).get("title"),
                        "peer_reviewed": r.get("source") == "MED", "retracted": "retract" in json.dumps(r.get("pubTypeList") or {}).lower()},
        })
    return out


def dblp(q, n=50, fetch=None):
    fetch = fetch or S.Fetch
    url = f"https://dblp.org/search/publ/api?q={_q(q)}&format=json&h={min(n, 100)}"
    hits = ((_json(fetch, url).get("result") or {}).get("hits") or {}).get("hit") or []
    out = []
    for h in hits:
        i = h.get("info") or {}
        out.append({
            "kind": "paper", "origin": "DBLP", "doi": (i.get("doi") or "").lower(),
            "title": S._clip(i.get("title") or "", 220), "url": i.get("ee") or i.get("url"),
            "year": int(i["year"]) if str(i.get("year", "")).isdigit() else None, "summary": "",
            "signals": {"venue": i.get("venue"), "peer_reviewed": i.get("type") in ("Journal Articles", "Conference and Workshop Papers"),
                        "citations": None},
        })
    return out


def github(q, n=30, page=1, fetch=None):
    fetch = fetch or S.Fetch
    url = f"https://api.github.com/search/repositories?q={_q(q)}&sort=stars&order=desc&per_page={min(n, 100)}&page={page}"
    out = []
    for r in _json(fetch, url).get("items", []):
        out.append({
            "kind": "repo", "origin": "GitHub", "title": r["full_name"], "url": r["html_url"],
            "year": int((r.get("pushed_at") or "0000")[:4]) or None, "summary": S._clip(r.get("description") or "", 400),
            "signals": {"stars": r.get("stargazers_count", 0), "archived": r.get("archived"), "pushed_at": r.get("pushed_at"),
                        "license": ((r.get("license") or {}).get("spdx_id"))},
        })
    return out


def hackernews(q, n=30, fetch=None):
    fetch = fetch or S.Fetch
    url = f"https://hn.algolia.com/api/v1/search?query={_q(q)}&tags=(story,comment)&hitsPerPage={min(n, 100)}"
    out = []
    for h in _json(fetch, url).get("hits", []):
        title = h.get("title") or h.get("story_title") or ""
        text = re.sub(r"<[^>]+>", " ", h.get("comment_text") or h.get("story_text") or "")
        out.append({
            "kind": "discussion", "origin": "Hacker News", "title": S._clip(title, 200),
            "url": f"https://news.ycombinator.com/item?id={h.get('objectID')}",
            "year": int((h.get("created_at") or "0000")[:4]) or None, "summary": S._clip(text, 900),
            "signals": {"points": h.get("points") or 0, "comments": h.get("num_comments") or 0},
        })
    return out


def stackexchange(q, n=30, site="stackoverflow", fetch=None):
    fetch = fetch or S.Fetch
    url = (f"https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=relevance&q={_q(q)}"
           f"&site={site}&pagesize={min(n, 100)}&filter=withbody")
    out = []
    for it in _json(fetch, url).get("items", []):
        out.append({
            "kind": "qa", "origin": f"Stack Exchange ({site})", "title": S._clip(it.get("title") or "", 200),
            "url": it.get("link"), "year": None, "summary": S._clip(re.sub(r"<[^>]+>", " ", it.get("body") or ""), 900),
            "signals": {"score": it.get("score", 0), "answered": it.get("is_answered"), "answers": it.get("answer_count", 0)},
        })
    return out


def wikipedia(q, n=15, fetch=None):
    fetch = fetch or S.Fetch
    url = (f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={_q(q)}&srlimit={min(n, 50)}"
           f"&format=json&utf8=1")
    out = []
    for it in ((_json(fetch, url).get("query") or {}).get("search") or []):
        t = it.get("title", "")
        out.append({
            "kind": "encyclopedia", "origin": "Wikipedia", "title": t,
            "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")), "year": None,
            "summary": S._clip(re.sub(r"<[^>]+>", "", it.get("snippet") or ""), 500),
            "signals": {"words": it.get("wordcount", 0)},
        })
    return out


def gdelt(q, n=50, fetch=None):
    fetch = fetch or S.Fetch
    url = (f"https://api.gdeltproject.org/api/v2/doc/doc?query={_q(q)}&mode=artlist&maxrecords={min(n, 250)}"
           f"&format=json&sort=hybridrel")
    out = []
    for a in (_json(fetch, url).get("articles") or []):
        d = a.get("seendate") or ""
        out.append({
            "kind": "news", "origin": f"News ({a.get('domain', '?')})", "title": S._clip(a.get("title") or "", 200),
            "url": a.get("url"), "year": int(d[:4]) if d[:4].isdigit() else None, "summary": "",
            "signals": {"domain": a.get("domain"), "language": a.get("language")},
        })
    return out


PAPER_SOURCES = {
    "openalex": lambda q, f: openalex(q, 100, 1, f),
    "semantic_scholar": lambda q, f: semantic_scholar(q, 100, 0, f),
    "crossref": lambda q, f: crossref(q, 50, 0, f),
    "arxiv": lambda q, f: arxiv(q, 50, 0, f),
    "europepmc": lambda q, f: europepmc(q, 50, f),
    "dblp": lambda q, f: dblp(q, 50, f),
}
OTHER_SOURCES = {
    "github": lambda q, f: github(q, 30, 1, f),
    "hackernews": lambda q, f: hackernews(q, 30, f),
    "stackexchange": lambda q, f: stackexchange(q, 30, "stackoverflow", f),
    "wikipedia": lambda q, f: wikipedia(q, 15, f),
    "news": lambda q, f: gdelt(q, 50, f),
    "devpost": lambda q, f: S.devpost(q, 12, f),
}


# ---------------------------------------------------------------- 3. dedupe / 4. score
def merge(found: list[dict]) -> list[dict]:
    by_key: dict[str, dict] = {}
    for s in found:
        key = ("doi:" + s["doi"]) if s.get("doi") else ("t:" + _norm_title(s.get("title")))
        if key in ("t:", "doi:"):
            continue
        alt = "t:" + _norm_title(s.get("title"))
        old = by_key.get(key) or by_key.get(alt)
        if not old:
            s = {**s, "found_in": [s["origin"]]}
            by_key[key] = s
            if alt != key:
                by_key.setdefault(alt, s)
            continue
        if s["origin"] not in old["found_in"]:
            old["found_in"].append(s["origin"])
        if len(s.get("summary") or "") > len(old.get("summary") or ""):
            old["summary"] = s["summary"]
        for k, v in (s.get("signals") or {}).items():
            ov = old["signals"].get(k)
            if v is not None and (ov is None or (isinstance(v, (int, float)) and isinstance(ov, (int, float)) and v > ov)
                                  or (v is True and not ov)):
                old["signals"][k] = v
        old["year"] = old.get("year") or s.get("year")
    seen, out = set(), []
    for s in by_key.values():
        if id(s) not in seen:
            seen.add(id(s))
            out.append(s)
    return out


def relevance(src: dict, topic_terms: set[str]) -> float:
    words = terms((src.get("title") or "") + " " + (src.get("summary") or ""))
    if not words or not topic_terms:
        return 0.0
    hit = sum(1 for w in words if w in topic_terms)
    title_hit = sum(1 for w in terms(src.get("title") or "") if w in topic_terms)
    return round(min(1.0, (hit / (8 + len(words) ** 0.5)) + 0.18 * title_hit), 3)


def score_all(found: list[dict], topic: str) -> list[dict]:
    tt = set(terms(topic))
    out = []
    for s in found:
        r = score(s)
        if len(s.get("found_in", [])) > 1:
            r["credibility"] = min(100, r["credibility"] + 3)
            r["why_trust"] = r["why_trust"] + [f"indexed by {len(s['found_in'])} databases"]
        if (s.get("signals") or {}).get("retracted"):  # veto last, so no bonus can lift it
            r.update(credibility=0, tier="retracted", caveats=["RETRACTED — do not cite"] + r["caveats"])
        r["relevance"] = relevance(s, tt)
        out.append(r)
    out.sort(key=lambda s: -(s["relevance"] * 0.6 + s["credibility"] / 100 * 0.4))
    for i, s in enumerate(out, 1):
        s["id"] = f"S{i}"
    return out


# ---------------------------------------------------------------- 5. evidence ledger
CLAIM_CUES = re.compile(
    r"(\d+(\.\d+)?\s?%|\bincreas|\breduc|\bimprov|\boutperform|\bfail|\bbarrier|\bchalleng|\blimit|\bcost|\baccura|"
    r"\badopt|\bfound that|\bshow(s|ed)? that|\bresult|\bsignificant|\bdeploy|\buser|\bpatient|\bfarmer|\bstudent)", re.I)
FINDING = re.compile(r"(\d+(\.\d+)?\s?%|\bfound that|\bshow(s|ed)? that|\bresults? (show|indicate|suggest)|"
                     r"\boutperform|\bimprov\w* .{0,30}\bby\b|\breduc\w* .{0,30}\bby\b|\bdropped|\bfail(ed|s)\b)", re.I)
FRAMING = re.compile(r"^(we (study|propose|present|introduce|investigate|describe)|this (paper|study|work|article))", re.I)
NEG = re.compile(r"\b(fail|did not|no significant|not improve|barrier|limitation|challenge|risk|bias|drop|decline|poor)\w*", re.I)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text or "") if 40 <= len(s.strip()) <= 420]


def ledger(ranked: list[dict], topic: str, limit: int = 160) -> list[dict]:
    tt = set(terms(topic))
    rows = []
    for s in ranked:
        if s.get("tier") == "retracted" or s.get("relevance", 0) < 0.05:
            continue
        for sent in sentences(s.get("summary") or ""):
            if not CLAIM_CUES.search(sent):
                continue
            w = set(terms(sent))
            # a result sentence rarely repeats the topic words, so lean on how relevant its source is
            rel = (len(w & tt) + 3 * s.get("relevance", 0)) / (1 + math.sqrt(len(w)))
            if FINDING.search(sent):
                rel *= 1.8          # a result ("improves accuracy by 18%") beats a description
            if re.search(r"\d+(\.\d+)?\s?%", sent):
                rel *= 1.3          # a number can be checked; prefer it
            if FRAMING.match(sent):
                rel *= 0.35         # "We study / This paper proposes …" says what they did, not what they found
            rows.append({
                "claim": sent, "source": s["id"], "origin": s["origin"], "title": s["title"], "url": s.get("url"),
                "year": s.get("year"), "credibility": s["credibility"], "kind": s["kind"],
                "stance": "against" if NEG.search(sent) else "for", "quantitative": bool(re.search(r"\d", sent)),
                "weight": round(rel * (0.4 + s["credibility"] / 100), 3),
            })
    rows.sort(key=lambda r: -r["weight"])
    per_src, out = Counter(), []
    for r in rows:  # at most 2 claims per source so one paper can't dominate
        if per_src[r["source"]] < 2:
            per_src[r["source"]] += 1
            out.append(r)
        if len(out) >= limit:
            break
    return out


def themes(rows: list[dict], topic: str, k: int = 6) -> list[dict]:
    tt = set(terms(topic))
    c = Counter(w for r in rows for w in set(terms(r["claim"])) if w not in tt and len(w) > 4)
    out = []
    for word, _ in c.most_common(k * 3):
        members = [r for r in rows if word in r["claim"].lower()]
        if len(members) >= 2 and not any(word in t["name"] for t in out):
            out.append({"name": word, "rows": members[:6],
                        "sources": sorted({r["source"] for r in members}, key=lambda x: int(x[1:]))})
        if len(out) >= k:
            break
    return out


# ---------------------------------------------------------------- orchestration
def gather(topic: str, fetch=None, queries: list[str] | None = None, paper_target: int = PAPER_TARGET,
           other_target: int = OTHER_TARGET, workers: int = 8, say=lambda *_: None) -> dict:
    """Keep widening (more queries, more indexes) until both targets are met or every query is spent."""
    qs = queries or expand(topic)
    fetch = fetch or polite(S.Fetch)  # injected fetches (tests, caches) are not throttled
    errors: list[str] = []
    found: list[dict] = []
    jobs = [(name, fn, q) for q in qs for name, fn in PAPER_SOURCES.items()] + \
           [(name, fn, q) for q in qs[: max(3, len(qs) // 2)] for name, fn in OTHER_SOURCES.items()]
    say(f"{len(qs)} queries × {len(PAPER_SOURCES) + len(OTHER_SOURCES)} sources")
    dead: Counter = Counter()

    def run(job):
        name, fn, q = job
        limit = 1 if name == "semantic_scholar" else 2
        if dead[name] >= limit:  # a source that failed twice (offline, rate-limited) is skipped for the rest of the run
            return name, [], "skipped"
        try:
            return name, fn(q, fetch), None
        except Exception as e:  # noqa: BLE001
            return name, [], str(e)[:140]

    # Collect garbage on the calling thread first: leftover GUI objects (Tk images from the desktop cat) must
    # never be finalised inside a worker thread — Tcl on Windows aborts the process if they are.
    import gc
    gc.collect()
    # throttled hosts serialise themselves, so many workers mostly overlap different hosts
    with ThreadPoolExecutor(max_workers=max(workers, 12)) as ex:
        futs = [ex.submit(run, j) for j in jobs]
        for f in as_completed(futs):
            name, res, err = f.result()
            if err and err != "skipped":
                dead[name] += 1
                errors.append(f"{name}: {err}")
            found.extend(res)
    merged = merge(found)
    ranked = score_all(merged, topic)
    papers = [s for s in ranked if s["kind"] == "paper" and s["relevance"] > 0]
    others = [s for s in ranked if s["kind"] != "paper" and s["relevance"] > 0]
    rows = ledger(ranked, topic)
    cov = {
        "queries": len(qs), "raw_hits": len(found), "unique": len(merged),
        "papers": len(papers), "papers_target": paper_target, "papers_met": len(papers) >= paper_target,
        "other": len(others), "other_target": other_target, "other_met": len(others) >= other_target,
        "strong": sum(s["tier"] == "strong" for s in ranked), "retracted": sum(s["tier"] == "retracted" for s in ranked),
        "peer_reviewed": sum(bool((s.get("signals") or {}).get("peer_reviewed")) for s in papers),
        "claims": len(rows), "sources_failed": sorted({e.split(':')[0] for e in errors}),
    }
    say(f"{cov['papers']} papers, {cov['other']} other sources, {cov['claims']} evidence claims")
    return {"topic": topic, "queries": qs, "sources": ranked, "papers": papers, "others": others,
            "ledger": rows, "themes": themes(rows, topic), "coverage": cov, "errors": sorted(set(errors))}


def coverage_md(cov: dict) -> str:
    ok = lambda b: "✅" if b else "⚠️"  # noqa: E731
    lines = [
        f"- {ok(cov['papers_met'])} **{cov['papers']} relevant papers** read (target {cov['papers_target']}), "
        f"{cov['peer_reviewed']} peer-reviewed",
        f"- {ok(cov['other_met'])} **{cov['other']} other sources** (code, discussions, Q&A, news, encyclopedia; target {cov['other_target']})",
        f"- {cov['queries']} queries → {cov['raw_hits']} hits → {cov['unique']} unique after merging duplicates across databases",
        f"- {cov['claims']} evidence claims extracted; {cov['strong']} strong sources; {cov['retracted']} retracted (excluded)",
    ]
    if cov["sources_failed"]:
        lines.append(f"- Could not reach: {', '.join(cov['sources_failed'])} (offline, blocked or rate-limited)")
    if not (cov["papers_met"] and cov["other_met"]):
        lines.append("- **Target not met** — treat conclusions below as provisional; rerun on a better network or "
                     "with a broader topic.")
    return "\n".join(lines)


def ledger_md(rows: list[dict], n: int = 25) -> str:
    out = ["| # | Claim (from the source) | Source | Cred. | Stance |", "|---|---|---|---|---|"]
    for i, r in enumerate(rows[:n], 1):
        c = r["claim"].replace("|", "/")
        out.append(f"| {i} | {c} | [{r['source']}]({r['url']}) {r['origin']} {r['year'] or ''} | {r['credibility']} | {r['stance']} |")
    return "\n".join(out)


def bibliography_md(ranked: list[dict], n: int = 160) -> str:
    out = []
    for s in ranked[:n]:
        why = ", ".join(s["why_trust"][:3]) or "—"
        cav = ("; ⚠ " + ", ".join(s["caveats"][:2])) if s["caveats"] else ""
        out.append(f"- **{s['id']}** [{s['title']}]({s.get('url')}) — {s['origin']} {s.get('year') or ''} · "
                   f"cred {s['credibility']} ({s['tier']}): {why}{cav}")
    return "\n".join(out)


def to_markdown(g: dict) -> str:
    th = "\n".join(f"- **{t['name']}** — {len(t['rows'])} claims from {', '.join(t['sources'][:8])}" for t in g["themes"])
    return (f"# Deep research: {g['topic']}\n\n## Coverage\n{coverage_md(g['coverage'])}\n\n"
            f"## Themes in the evidence\n{th or '- (not enough claims to cluster)'}\n\n"
            f"## Evidence ledger (top claims, each traceable)\n{ledger_md(g['ledger'])}\n\n"
            f"## Sources (ranked by relevance × credibility)\n{bibliography_md(g['sources'])}\n")
