# AI Marketing Intelligence Assistant - SEO Audit

A web app for marketing teams. Enter a product website URL; the app **crawls** the site, measures **five SEO
metrics**, computes a **deterministic 0-100 SEO score**, explains every problem with **evidence and a rule-based
severity**, and uses an **LLM (Gemini or Groq)** only to write fixes and a prioritised action list. Every AI
proposal is **re-checked by code** (e.g. a proposed title must really be 30-60 characters) before it counts.

> Metric values and scores always come from the crawler and the scoring engine, never from the LLM.
> If the LLM is missing or fails, the audit still completes with rule-based recommendations.

## Features

| Area | What it does |
|---|---|
| Crawler | Same-domain BFS crawl, robots.txt + Crawl-delay respected, rate limiting, timeouts, redirect handling, de-duplication, page/depth limits, SSRF protection (private IPs, localhost, cloud metadata, redirect hops) |
| 5 metrics | 1. Title & meta description (RSG rule: 30-60 / 70-160 chars) · 2. Broken internal links (RSG rule: zero) · 3. Page response time (TTFB) · 4. Image alt-text coverage · 5. Heading structure |
| Scoring | 20 points per metric; transparent per-metric formulas; "not applicable" and "not measured" handled explicitly |
| Issues | Problem, affected page/element, measured vs expected, **verified root cause** vs **unverified possible causes**, impact, severity + the rule that produced it, evidence (HTML snippet, HTTP status) |
| AI | Per-issue solution, steps, proposed content (title/meta/alt text/replacement link), JSON-validated; action-plan wording |
| Before / after | Side-by-side current vs proposed (labelled AI-generated or rule-based; never applied to the site) |
| Impact & projection | Per-issue simulated score gain; interactive projected score using the same scoring engine |
| Action plan | Fix immediately / Fix this week / Plan for improvement |
| Report | 13-section report page, PDF export (browser print), JSON download, Markdown export |
| History | SQLite storage, re-open past audits, compare two audits of the same site |

## Technology stack

- **Backend:** Python 3.12, FastAPI, httpx (async HTTP), BeautifulSoup (HTML parsing), Pydantic, SQLite (`sqlite3`)
- **Frontend:** React 18 + TypeScript, Vite, Tailwind CSS, Recharts, React Router
- **AI:** Gemini (`gemini-flash-latest` default) or Groq (`llama-3.3-70b-versatile`) via their REST APIs - no SDK or agent framework
- **Tests:** pytest with `httpx.MockTransport` (a fake website) - no network or paid API needed

## Architecture

```
Browser (React) --/api--> FastAPI (main.py)
                              |
                              v
                     audit_service.py  (orchestrates the pipeline, tracks progress)
   url_validation -> crawler -> extractor -> link_checker -> metrics/* (5 analyzers)
        -> scoring (deterministic) -> severity + issues -> ai/recommendations (LLM + code re-check)
        -> projection (same scoring engine) -> ai/action_plan -> db (SQLite)
```

| Module | Responsibility |
|---|---|
| `app/url_validation.py` | Validate/normalise URLs; block private/loopback/reserved IPs (incl. NAT64 and IPv4-mapped forms) |
| `app/crawler.py` | Polite async crawler: rate limiter, concurrency cap, robots.txt, manual redirects (each hop SSRF-checked), TTFB timing |
| `app/extractor.py` | Title, meta description, headings, images, internal links, text excerpt from HTML |
| `app/link_checker.py` | Status of every unique internal link; HEAD then GET confirmation; 5xx retried; 429/timeouts = unverified |
| `app/metrics/*.py` | One file per metric: check units, per-page table, issues |
| `app/scoring.py` | Metric aggregation + weighted overall score (the only place scores are computed) |
| `app/severity.py` | Documented severity rules |
| `app/issues.py` | Builds evidence-backed `Issue` objects |
| `app/ai/` | LLM client, recommendation validation, rule-based fallback, action plan |
| `app/projection.py` | Projected score simulation |
| `app/db.py`, `app/compare.py` | Audit history and audit-to-audit comparison |

**Key idea - check units.** Every metric is built from small "check units" (one title check per page, one alt check
per image, one status check per link). A unit has a value from 0 to 1. Scores are aggregated from units. A projection
sets the units that selected fixes would resolve to 1 and runs the *same* aggregation, so current and projected
scores are directly comparable.

## Prerequisites

Python 3.10+ (tested on 3.12), Node.js 18+ (tested on 18.19), npm.

## Installation

```bash
# Backend
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp ../.env.example .env          # then add your LLM API key (optional)

# Frontend
cd ../frontend
npm install
```

## Environment variables (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `gemini` | `gemini`, `groq` or `none` |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | - / `gemini-flash-latest` | Gemini credentials (free tier works) |
| `GROQ_API_KEY` / `GROQ_MODEL` | - / `llama-3.3-70b-versatile` | Groq credentials |
| `LLM_TIMEOUT_SECONDS` | `45` | Per LLM request |
| `LLM_MAX_ISSUES` | `24` | Highest-severity issues sent to the LLM (others get rule-based fixes) |
| `CRAWL_MAX_PAGES` / `CRAWL_MAX_DEPTH` | `30` / `3` | Crawl limits |
| `CRAWL_CONCURRENCY` / `CRAWL_DELAY_SECONDS` | `3` / `0.5` | Politeness (max ~2 requests/second) |
| `CRAWL_TIMEOUT_SECONDS` | `12` | Per request |
| `LINK_CHECK_LIMIT` | `150` | Max extra link-status requests per audit |
| `ENABLE_PAGESPEED` / `PAGESPEED_API_KEY` | `false` | Optional Google PageSpeed Insights (Lighthouse) for the homepage |
| `DATABASE_PATH` | `data/audits.db` | SQLite file |
| `CORS_ORIGINS` | `http://localhost:5173` | Only needed if the frontend calls the API directly |

API keys stay in the backend; the frontend never sees them.

## Running

```bash
# Terminal 1 - backend (http://localhost:8000, interactive API docs at /docs)
cd backend && .venv/bin/uvicorn app.main:app --port 8000

# Terminal 2 - frontend (http://localhost:5173; Vite picks the next free port if 5173 is busy)
cd frontend && npm run dev
```

Open the frontend URL, enter a website (e.g. `https://www.notion.com`) and click **Start SEO audit**.
A 30-page audit takes roughly 1.5-2 minutes because the crawler deliberately waits between requests.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -v
```

43 tests (all passing) covering: valid / invalid / missing URLs, SSRF blocking (incl. redirects to private IPs and
NAT64), title & meta extraction, malformed HTML, broken-link detection (404, redirects, robots-skipped, 429/timeouts
as unverified, HEAD-404-but-GET-200), image alt analysis, heading rules, scoring maths, not-applicable/unavailable
metrics, severity rules, projection logic, LLM failure fallback, invalid LLM JSON, rejection of invalid AI proposals
and hallucinated issue IDs, and full API round-trips against a fake website.

## API

Full interactive schema: `http://localhost:8000/docs` (OpenAPI generated from the Pydantic models in `app/models.py`).

| Method & path | Description | Success |
|---|---|---|
| `POST /api/audit` | Run an audit and return the full result JSON (synchronous) | 200 |
| `POST /api/audits` | Start an audit in the background | 202 `{audit_id, status_url}` |
| `GET /api/audits/{id}` | Status, live progress, and the result when complete | 200 |
| `GET /api/audits` | Audit history | 200 |
| `POST /api/audits/{id}/projection` | `{"issue_ids": [...]}` -> projected score (simulation) | 200 |
| `GET /api/compare?a={id}&b={id}` | Compare two audits of the same site | 200 |
| `GET /api/health` | Health, LLM configuration and crawl limits | 200 |

Request body for `POST /api/audit(s)`: `{"url": "https://www.example.com", "max_pages": 30, "max_depth": 3, "use_ai": true}`
(only `url` is required).

Errors always look like `{"error": {"code": "...", "message": "..."}}`:

| HTTP | `code` | When |
|---|---|---|
| 422 | `missing_url` / `invalid_request` | No `url` field / wrong field types (e.g. `max_pages: 500`) |
| 400 | `invalid_url`, `unsupported_scheme`, `unsupported_port`, `blocked_host`, `dns_failure` | Bad or unsafe URL |
| 502 | `site_unreachable`, `site_error` | Cannot connect / homepage returns 4xx-5xx |
| 504 | `timeout` | Homepage did not respond in time |
| 422 | `not_html` | URL is not an HTML page |
| 404 | `not_found` | Unknown audit ID |

Example:

```bash
curl -s -X POST localhost:8000/api/audit -H 'content-type: application/json' \
     -d '{"url":"https://www.notion.com","max_pages":10}' | python3 -m json.tool | head -40

curl -s -X POST localhost:8000/api/audit -H 'content-type: application/json' -d '{"url":"http://127.0.0.1"}'
# {"error":{"code":"blocked_host","message":"Private, loopback or reserved IP addresses cannot be audited."}}
```

Top-level result fields: `id, url, site_name, domain, started_at, finished_at, pages_discovered, pages_crawled,
crawl_errors[], crawl_notes[], metrics[5], score, issues[], severity_counts, projection, action_plan[], ai, pages[], pagespeed`.

Export a stored audit as Markdown: `cd backend && .venv/bin/python export_markdown.py latest`.

## Limitations (honest list)

- Reads **server-rendered HTML only** - content added by JavaScript is invisible (e.g. a page that sets its title client-side will show as "missing title").
- Performance = **TTFB from one location, one sample**. It is not Core Web Vitals; results vary between runs. Optional PageSpeed Insights adds real Lighthouse data for the homepage.
- Crawl is a **sample** (default 30 pages, 150 extra link checks); skipped links are counted and listed, not hidden.
- Alt-text accuracy and AI-proposed alt text cannot be verified automatically.
- Background audits run in-process; an audit running during a server restart is marked failed.

See `DECISIONS.md`, `AI_USAGE.md`, `RESULTS.md` and `docs/`.
# RSG_ASSESSMENT_II
# RSG_ASSESSMENT_II
# Assessment2
