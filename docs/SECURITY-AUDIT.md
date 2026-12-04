# Security audit — v0.1 (2026-12-04)

Scope: Wren engine local API (`wren/server.py`), web panel (`wren/data/hud.html`), VS Code extension, static site.

| # | Item | Status | Evidence / note |
|---|---|---|---|
| 1 | SQL injection | N/A | No database. |
| 2 | XSS | PASS | Panel, HUD and site insert model/user text with `textContent`; site search escapes; webview has a nonce CSP; HUD now has a CSP (`hud.html`). |
| 3 | CSRF | PASS | All actions need the `X-Wren-Token` header; no cookies. |
| 4 | File uploads | N/A | None. |
| 5 | SSRF | PASS | Research fetches only fixed hosts (arXiv, OpenAlex, S2, GitHub, HN, Devpost). |
| 6 | IDOR / path traversal | PASS (fixed) | `/propose` rejects paths outside the project (`server.py` `propose`). The extension now refuses "Show me" paths outside the project (`extension.js` `showMe`). |
| 7 | Rate limiting | N/A | Loopback-only, single user. |
| 8 | Password hashing | N/A | No accounts. |
| 9 | MFA | N/A | No accounts. |
| 10 | Server-side permissions | PASS | `config.require` enforced in the engine; 403 includes the permission name. |
| 11 | Row-level security | N/A | No database. |
| 12 | JWT | N/A | Random 24-byte token in `~/.wren/token`, mode 600. |
| 13 | API keys server-side | PASS | Keys read from env vars; `config.save` strips `api_key`; `.env` never indexed. |
| 14 | Token storage | PASS (note) | The HUD URL carries the token for localhost only; the page sets `no-referrer`. |
| 15 | Default credentials | PASS | None. |
| 16 | CORS | PASS | No CORS headers, so browsers can't read responses cross-origin. A `Host` allowlist blocks DNS rebinding (added, tested). |
| 17 | Webhooks | N/A | None. |
| 18 | Source maps | N/A | No bundling. |
| 19 | Logs | PASS | Server request logging disabled; errors returned only to the local client. |
| 20 | Dependencies | PASS | Zero runtime dependencies. |
| 21 | CodeRabbit PR review | TODO | Install the CodeRabbit GitHub app on the repo. The free plan gives summaries only on private repos; full reviews once the repo is public. |
| 22 | PentAGI | N/A | No deployed server. If the site is hosted, it's static. |

Built-in scanner on Wren's own source: 0 critical/high findings (enforced by `test_wren_source_is_clean`).
