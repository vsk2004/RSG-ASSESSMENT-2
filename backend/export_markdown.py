"""Export a stored audit as a Markdown report (used to produce RESULTS.md).

Usage (from backend/):
    .venv/bin/python export_markdown.py <audit_id> > report.md
    .venv/bin/python export_markdown.py latest > report.md

Every number comes from the stored audit JSON - nothing is typed by hand.
"""
import sys
from urllib.parse import urlparse

from app import db


def path(u: str) -> str:
    p = urlparse(u)
    return (p.path or "/") + (f"?{p.query}" if p.query else "")


def esc(s) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def render(r: dict) -> str:
    out = []
    w = out.append
    w(f"## Audit summary\n")
    w(f"| Field | Value |\n|---|---|")
    for k, v in [("Website", r["site_name"]), ("URL", r["url"]), ("Audit ID", r["id"]),
                 ("Started (UTC)", r["started_at"]), ("Finished (UTC)", r["finished_at"]),
                 ("Pages discovered", r["pages_discovered"]), ("Pages crawled successfully", r["pages_crawled"]),
                 ("Crawl errors", len(r["crawl_errors"])), ("Issues detected", len(r["issues"])),
                 ("Severity counts", ", ".join(f"{k}: {v}" for k, v in r["severity_counts"].items())),
                 ("LLM", f"{r['ai']['provider']} ({', '.join(r['ai'].get('models_used') or {}) or r['ai']['model']}) - {'used for ' + str(r['ai']['issues_with_ai']) + ' issues' if r['ai']['used'] else 'not used (' + (r['ai']['errors'][0] if r['ai']['errors'] else 'disabled') + ')'}")]:
        w(f"| {k} | {esc(v)} |")
    s = r["score"]
    w(f"\n## Overall SEO score: **{s['overall']} / 100 - {s['status']}**\n")
    w("Equal weights (20 points per metric), computed by `scoring.py`. "
      f"Main factors reducing the score: {', '.join(s['top_detractors']) or 'none'}.\n")
    w("| Metric | Status | Score /100 | Points /20 | Measured result |\n|---|---|---|---|---|")
    for m in r["metrics"]:
        w(f"| {m['name']} | {m['status']} | {m['score']} | {m['contribution']} | {esc(m['headline'])} |")

    w("\n## The five metrics in detail\n")
    for m in r["metrics"]:
        w(f"### {m['name']} - {m['score']}/100 ({m['status']})\n")
        w(f"- **Thresholds:** {esc('; '.join(f'{k}: {v}' for k, v in m['thresholds'].items()))}")
        w(f"- **Measured:** {esc(', '.join(f'{k}={v}' for k, v in m['measured'].items() if not isinstance(v, list)))}")
        if m["limitations"]:
            w(f"- **Limitations:** {esc(m['limitations'])}")
        w("")
        if m["key"] == "titles_meta":
            w("| Page | Title (chars) | Title | Meta (chars) | Meta |\n|---|---|---|---|---|")
            for p in m["pages"]:
                w(f"| `{path(p['url'])}` | {esc((p['title'] or '(missing)')[:70])} ({p['title_length']}) | {'Pass' if p['title_pass'] else 'Fail: ' + p['title_reason']} "
                  f"| {p['meta_length']} | {'Pass' if p['meta_pass'] else 'Fail: ' + p['meta_reason']} |")
        elif m["key"] == "broken_links":
            d = m["pages"][0] if m["pages"] else {"broken": [], "redirects": []}
            w("| Broken URL | HTTP status | Found on |\n|---|---|---|")
            for b in d["broken"]:
                w(f"| `{path(b['url'])}` | {b['status']} | {', '.join('`' + path(f) + '`' for f in b['found_on'])} |")
            if not d["broken"]:
                w("| (none) | | |")
            w(f"\nRedirecting (working) links: {len(d['redirects'])}. Unverified: {len(d.get('unverified', []))}.")
        elif m["key"] == "performance":
            w("| Page (slowest first) | TTFB ms | Full HTML ms | Grade |\n|---|---|---|---|")
            for p in m["pages"][:10]:
                w(f"| `{path(p['url'])}` | {round(p['ttfb_ms'])} | {round(p['response_time_ms'])} | {p['grade']} |")
            if len(m["pages"]) > 10:
                w(f"| ... {len(m['pages']) - 10} more pages | | | |")
        elif m["key"] == "image_alt":
            w("| Page | Images | Missing alt | Coverage |\n|---|---|---|---|")
            for p in sorted(m["pages"], key=lambda p: p["coverage"])[:10]:
                w(f"| `{path(p['url'])}` | {p['images']} | {p['missing_alt']} | {p['coverage']}% |")
        elif m["key"] == "headings":
            w("| Page | H1 count | Skipped levels | Result |\n|---|---|---|---|")
            for p in m["pages"]:
                if not p["pass"]:
                    w(f"| `{path(p['url'])}` | {p['h1_count']} | {p['skips']} | {'Partial (0.5)' if p.get('value') == 0.5 else 'Fail'} |")
            w(f"\nPages not listed passed (exactly one H1, no skipped levels).")
        w("")

    w("## Detected issues (with severity, verified root cause and evidence)\n")
    w("| # | Severity | Issue | Page | Measured | Expected | Verified root cause |\n|---|---|---|---|---|---|---|")
    for n, i in enumerate(r["issues"], 1):
        w(f"| {n} | {i['severity']} | {esc(i['title'])} | `{path(i['page_url'])}` | {esc(i['measured_value'])} | {esc(i['expected_value'])} | {esc(i['root_cause'][:160])} |")

    w("\n## Recommendations (AI or rule-based, labelled)\n")
    w("One example per issue type (highest severity first); every issue has its own recommendation in the app.\n")
    seen_types = set()
    for i in r["issues"]:
        rec = i.get("recommendation")
        if not rec or i["type"] in seen_types:
            continue
        seen_types.add(i["type"])
        w(f"**{i['title']}** - `{path(i['page_url'])}` - _{'AI-generated' if rec['source'] == 'ai' else 'rule-based'}_  ")
        w(f"{rec['solution']} {rec['why']}  ")
        if rec.get("proposed_content"):
            proposal = " / ".join(x.strip() for x in rec["proposed_content"].splitlines() if x.strip())
            w(f"Proposed (not applied): `{esc(proposal[:220])}` - check: {esc(rec.get('proposed_content_check'))}  ")
        w(f"Impact: {i['impact_analysis'].get('expected_technical_improvement', '')}\n")

    p = r.get("projection")
    if p:
        w(f"## Current vs projected score\n\n**{p['current']['overall']} -> {p['projected']['overall']} (+{p['improvement']})** - "
          f"_{p['label']}_. Assumes {len(p['resolved_issue_ids'])} fixes; {len(p['remaining_issue_ids'])} issues remain "
          "(performance fixes are excluded by default because their outcome cannot be predicted).\n")

    w("## Prioritised action plan\n")
    w("| # | Bucket | Action | Severity | Pages | Simulated gain | Source |\n|---|---|---|---|---|---|---|")
    for a in r["action_plan"]:
        w(f"| {a['order']} | {a['bucket']} | {esc(a['title'])} | {a['severity']} | {len(a['affected_pages'])} | +{a['score_gain']} | {a['source']} |")

    w("\n## Crawl log\n")
    for note in r["crawl_notes"]:
        w(f"- {note}")
    for e in r["crawl_errors"]:
        w(f"- Crawl failure (not an SEO issue): `{path(e['url'])}` - {e['reason']}")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    audit_id = sys.argv[1]
    if audit_id == "latest":
        audit_id = next(a["id"] for a in db.list_audits() if a["status"] == "completed")
    row = db.get(audit_id)
    if not row or not row["result"]:
        sys.exit(f"No completed audit '{audit_id}'")
    sys.stdout.write(render(row["result"]))
