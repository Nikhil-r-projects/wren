"""Deterministic fake internet for tests: every free API Wren uses, answering from generated data."""
import hashlib
import json
import urllib.parse

TOPIC_WORDS = ["pothole", "detection", "road", "riders", "smartphone", "accelerometer", "city"]


def _h(*parts) -> int:
    return int(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def _abstract(i, q):
    w = TOPIC_WORDS
    return (f"We study {w[i % 7]} {w[(i + 1) % 7]} for {q}. Our results show that the method improves accuracy by "
            f"{10 + i % 30}% on a dataset of {100 + i} road segments. Adoption by users dropped after two weeks, "
            f"a key barrier for deployment in the city. We found that low-cost smartphone sensors work offline.")


def fake_fetch(url, *a, **kw):
    u = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(u.query)
    q = (qs.get("search") or qs.get("query") or qs.get("q") or qs.get("srsearch") or [""])[0]
    host = u.netloc
    n = 20
    if host == "api.openalex.org":
        return json.dumps({"results": [{"display_name": f"OA paper {i} on {q}", "doi": f"https://doi.org/10.1/oa{_h(q, i)}",
                                        "publication_year": 2020 + i % 6, "cited_by_count": i * 7, "type": "article",
                                        "primary_location": {"source": {"display_name": "Journal of Roads"}},
                                        "abstract_inverted_index": {w: [k] for k, w in enumerate(_abstract(i, q).split())},
                                        "is_retracted": i == 3} for i in range(n)]})
    if host == "api.semanticscholar.org":
        return json.dumps({"data": [{"title": f"OA paper {i} on {q}", "year": 2021, "citationCount": i * 9,
                                     "externalIds": {"DOI": f"10.1/oa{_h(q, i)}"}, "abstract": _abstract(i, q),
                                     "venue": "ICRA", "publicationTypes": ["Conference"], "url": f"https://s2/{i}"}
                                    for i in range(n)]})
    if host == "api.crossref.org":
        return json.dumps({"message": {"items": [{"DOI": f"10.2/cr{_h(q, i)}", "title": [f"Crossref study {i} {q}"],
                                                  "abstract": "<jats:p>" + _abstract(i + 50, q) + "</jats:p>",
                                                  "is-referenced-by-count": i, "container-title": ["Transport Res"],
                                                  "issued": {"date-parts": [[2019 + i % 7]]}, "type": "journal-article"}
                                                 for i in range(n)]}})
    if host == "export.arxiv.org":
        es = "".join(f"<entry><id>http://arxiv.org/abs/{_h(q, i)}</id><title>arXiv {i} {q}</title>"
                     f"<published>2024-01-01</published><summary>{_abstract(i + 90, q)}</summary></entry>" for i in range(n))
        return f'<feed xmlns="http://www.w3.org/2005/Atom">{es}</feed>'
    if host == "www.ebi.ac.uk":
        return json.dumps({"resultList": {"result": [{"title": f"PMC {i} {q}", "pubYear": "2022", "citedByCount": 3,
                                                      "abstractText": _abstract(i + 130, q), "source": "MED", "id": str(i)}
                                                     for i in range(10)]}})
    if host == "dblp.org":
        raise OSError("dblp bot check")
    if host == "api.github.com":
        return json.dumps({"items": [{"full_name": f"dev{i}/{q.split()[0] if q else 'x'}-pothole-app{i}",
                                      "html_url": f"https://github.com/dev{i}/p{_h(q, i)}", "description": f"pothole detection app {q}",
                                      "stargazers_count": 1500 if i == 0 else i * 10, "pushed_at": "2026-10-01T00:00:00Z",
                                      "license": {"spdx_id": "MIT"}} for i in range(8)]})
    if host == "hn.algolia.com":
        return json.dumps({"hits": [{"title": f"Ask HN: {q} {i}", "objectID": str(_h(q, i)), "points": i * 5,
                                     "comment_text": "Users stopped using our pothole app because it drains battery; adoption failed.",
                                     "created_at": "2025-03-01"} for i in range(8)]})
    if host == "api.stackexchange.com":
        return json.dumps({"items": [{"title": f"How to read accelerometer for {q} {i}", "link": f"https://so/{_h(q, i)}",
                                      "score": i, "is_answered": True, "body": "Use a high-pass filter on the accelerometer."}
                                     for i in range(6)]})
    if host == "en.wikipedia.org":
        return json.dumps({"query": {"search": [{"title": f"Pothole {q} {i}", "snippet": "A pothole is a depression in a road surface."}
                                                for i in range(4)]}})
    if host == "api.gdeltproject.org":
        return json.dumps({"articles": [{"title": f"City fixes potholes {q} {i}", "url": f"https://news/{_h(q, i)}",
                                         "domain": "thehindu.com", "seendate": "20261101"} for i in range(6)]})
    if host == "devpost.com":
        return "<html></html>"
    raise OSError(f"no fake for {host}")
