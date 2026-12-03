"""Metric 2 - Broken internal links (mandatory RSG metric). Pass rule: zero broken links.

Units: one per internal link whose status could be verified (ok/redirect = 1, broken = 0).
Score = 100 - 20 per unique broken URL (floor 0); a single broken link already fails
the metric, matching the RSG "zero broken links" rule.
Unverified (timeouts, 429) and skipped links are reported but not scored.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from urllib.parse import urlparse

from ..issues import make_issue, path_of
from ..models import CheckUnit, Evidence, Issue, LinkCheck, PageData
from . import build_metric


def replacement_candidates(broken_url: str, pages: list[PageData], limit: int = 3) -> list[str]:
    """Crawled pages that returned 200 and have a similar path. These are VERIFIED
    destinations; the LLM may only choose from this list."""
    bp = urlparse(broken_url).path.rstrip("/").lower()
    scored = []
    for p in pages:
        if not p.ok or p.status_code != 200:
            continue
        cp = urlparse(p.final_url or p.url).path.rstrip("/").lower()
        ratio = SequenceMatcher(None, bp, cp).ratio()
        if ratio >= 0.6:
            scored.append((ratio, p.final_url or p.url))
    return [u for _, u in sorted(scored, reverse=True)[:limit]]


def analyze(checks: list[LinkCheck], pages: list[PageData], home_url: str):
    units: list[CheckUnit] = []
    issues: list[Issue] = []
    snippets = {(p.url, l.url): l.snippet for p in pages for l in p.internal_links}
    counts = {o: 0 for o in ("ok", "redirect", "broken", "unverified", "skipped")}
    for c in checks:
        counts[c.outcome] += 1

    broken_rows, redirect_rows, unverified_rows = [], [], []
    for c in sorted(checks, key=lambda c: c.url):
        if c.outcome in ("ok", "redirect", "broken"):
            unit_id = f"link::{c.url}"
            units.append(CheckUnit(id=unit_id, page_url=c.found_on[0] if c.found_on else c.url,
                                   value=0.0 if c.outcome == "broken" else 1.0, label=f"Link {path_of(c.url)}"))
        if c.outcome == "broken":
            broken_rows.append({"url": c.url, "status": c.status_code, "found_on": c.found_on, "final_url": c.final_url})
            on_home = home_url in c.found_on
            candidates = replacement_candidates(c.url, pages)
            issues.append(make_issue(
                metric="broken_links", type="broken_link",
                title=f"Broken internal link (HTTP {c.status_code})",
                description=f"{path_of(c.url)} returns HTTP {c.status_code} and is linked from {len(c.found_on)} page(s).",
                page_url=c.found_on[0] if c.found_on else c.url, element=f'<a href="{c.url}">',
                measured_value=f"HTTP {c.status_code}", expected_value="HTTP 200 (or a redirect to a working page)",
                root_cause=(f"A request to {c.url} returned HTTP {c.status_code}"
                            + (f" after redirecting to {c.final_url}" if c.redirected else "")
                            + (" (confirmed by a second request)." if (c.status_code or 0) >= 500 else ".")),
                possible_causes=(["The page was removed or renamed without a redirect (unverified)."]
                                 if (c.status_code or 0) < 500 else
                                 ["Server-side error on the destination page (unverified; may be intermittent)."]),
                impact="Visitors hit a dead end and leave; crawlers waste budget and the link passes no value.",
                evidence=[Evidence(page_url=src, element="<a>", html_snippet=snippets.get((src, c.url)),
                                   measured_value=f"HTTP {c.status_code}", expected_value="HTTP 2xx/3xx",
                                   http_status=c.status_code, observation=f"Link found on {src}")
                          for src in c.found_on[:10]],
                unit_ids=[unit_id], key=c.url,
                severity_ctx={"found_on_count": len(c.found_on), "on_homepage": on_home},
                before={"field": "link", "current": c.url, "status": c.status_code, "found_on": c.found_on,
                        "verified_candidates": candidates}))
        elif c.outcome == "redirect":
            redirect_rows.append({"url": c.url, "status": c.status_code, "final_url": c.final_url, "found_on": c.found_on})
        elif c.outcome == "unverified":
            unverified_rows.append({"url": c.url, "note": c.note, "found_on": c.found_on})

    if redirect_rows:
        issues.append(make_issue(
            metric="broken_links", type="redirect_links",
            title=f"{len(redirect_rows)} internal links point to redirecting URLs",
            description="These links work, but go through a redirect first. Not broken - an optimisation opportunity.",
            page_url=redirect_rows[0]["found_on"][0] if redirect_rows[0]["found_on"] else home_url,
            element="<a href>", measured_value=f"{len(redirect_rows)} redirecting links",
            expected_value="Links point directly at the final URL",
            root_cause="The linked URLs answered with a 3xx redirect before reaching a working page.",
            impact="Each redirect adds a round-trip for users and crawlers.",
            evidence=[Evidence(page_url=r["found_on"][0] if r["found_on"] else home_url, measured_value=f"{r['url']} -> {r['final_url']}",
                               observation="Redirect followed to a working page") for r in redirect_rows[:10]],
            key="site"))

    verified = counts["ok"] + counts["redirect"] + counts["broken"]
    metric = build_metric(
        "broken_links", units,
        headline=f"{counts['broken']} broken out of {verified} verified internal links",
        measured={"unique_internal_links": len(checks), "verified": verified, **counts},
        thresholds={"pass": "0 broken links (RSG rule)", "score": "100 - 20 points per broken URL"},
        how_measured="Every unique internal <a href> on crawled pages is requested (status reused from the crawl "
                     "when known, HEAD with GET fallback otherwise). 4xx/5xx after redirects = broken; 5xx is "
                     "re-checked once. Timeouts and HTTP 429 are 'unverified', never 'broken'.",
        why_it_matters="Broken links frustrate visitors at the moment they are trying to go deeper into the site, "
                       "and waste search-engine crawl effort.",
        limitations="Links disallowed by robots.txt or beyond the link-check limit are skipped and listed. "
                    "Links added only by JavaScript are not seen.",
        pages=[{"broken": broken_rows, "redirects": redirect_rows, "unverified": unverified_rows}],
        not_applicable=len(checks) == 0)
    return metric, issues
