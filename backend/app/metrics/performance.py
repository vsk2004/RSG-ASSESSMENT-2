"""Metric 3 - Page response performance (chosen metric).

Measured: Time To First Byte (TTFB) and total HTML download time for each crawled
page, from the auditing server, including redirect hops.

Thresholds for TTFB follow web.dev guidance: good <= 800 ms, needs improvement <= 1800 ms,
poor > 1800 ms. Units: one per page; good = 1, needs improvement = 0.5, poor = 0.

IMPORTANT: this is server response time, NOT a Core Web Vitals assessment. It does
not include rendering, JavaScript or images. Optional PageSpeed Insights data (real
Lighthouse metrics) is shown separately when enabled.
"""
from __future__ import annotations

from statistics import mean

from ..issues import make_issue
from ..models import CheckUnit, Evidence, Issue, PageData
from . import build_metric

TTFB_GOOD_MS = 800
TTFB_POOR_MS = 1800


def grade(ttfb: float) -> tuple[float, str]:
    if ttfb <= TTFB_GOOD_MS:
        return 1.0, "good"
    if ttfb <= TTFB_POOR_MS:
        return 0.5, "needs_improvement"
    return 0.0, "poor"


def analyze(pages: list[PageData], home_url: str):
    measured = [p for p in pages if p.ok and p.ttfb_ms is not None]
    units, issues, rows = [], [], []
    for p in measured:
        value, label = grade(p.ttfb_ms)
        unit_id = f"perf::{p.url}"
        units.append(CheckUnit(id=unit_id, page_url=p.url, value=value, label="TTFB"))
        rows.append({"url": p.url, "ttfb_ms": p.ttfb_ms, "response_time_ms": p.response_time_ms,
                     "size_kb": round((p.size_bytes or 0) / 1024, 1), "grade": label,
                     "redirects": len(p.redirect_chain)})
        if label != "good":
            issue_type = "ttfb_poor" if label == "poor" else "ttfb_moderate"
            causes = ["Slow server-side rendering or database queries (unverified).",
                      "No CDN/edge caching for this HTML (unverified).",
                      "Network distance between the audit server and the website's servers (unverified)."]
            if p.redirect_chain:
                causes.insert(0, f"Verified: the request went through {len(p.redirect_chain)} redirect(s), which adds time.")
            issues.append(make_issue(
                metric="performance", type=issue_type,
                title=f"Slow server response ({round(p.ttfb_ms)} ms TTFB)",
                description=f"The server took {round(p.ttfb_ms)} ms to start responding.",
                page_url=p.url, element="HTTP response", measured_value=f"{round(p.ttfb_ms)} ms TTFB",
                expected_value=f"<= {TTFB_GOOD_MS} ms",
                root_cause=f"Measured TTFB of {round(p.ttfb_ms)} ms exceeds the {TTFB_GOOD_MS} ms 'good' threshold"
                           f"{' and the ' + str(TTFB_POOR_MS) + ' ms poor threshold' if label == 'poor' else ''}.",
                possible_causes=causes,
                impact="Slow responses delay everything else on the page; users on mobile are most affected.",
                evidence=[Evidence(page_url=p.url, measured_value=f"TTFB {p.ttfb_ms} ms; full HTML {p.response_time_ms} ms",
                                   expected_value=f"TTFB <= {TTFB_GOOD_MS} ms", http_status=p.status_code,
                                   observation="Single measurement from the audit server; redirects included.")],
                unit_ids=[unit_id], is_homepage=p.url == home_url,
                before={"field": "performance", "current": f"{p.ttfb_ms} ms"}))

    ttfbs = [p.ttfb_ms for p in measured]
    rows.sort(key=lambda r: r["ttfb_ms"], reverse=True)
    metric = build_metric(
        "performance", units,
        headline=(f"Average TTFB {round(mean(ttfbs))} ms; {sum(1 for u in units if u.value == 1)}/{len(units)} pages good"
                  if ttfbs else "No pages could be timed"),
        measured={"pages_timed": len(ttfbs),
                  "avg_ttfb_ms": round(mean(ttfbs), 1) if ttfbs else None,
                  "max_ttfb_ms": max(ttfbs) if ttfbs else None,
                  "avg_response_ms": round(mean(p.response_time_ms for p in measured), 1) if measured else None,
                  "slowest_pages": [r["url"] for r in rows[:5]],
                  "pages_over_threshold": sum(1 for u in units if u.value < 1)},
        thresholds={"good": f"TTFB <= {TTFB_GOOD_MS} ms", "needs_improvement": f"<= {TTFB_POOR_MS} ms",
                    "poor": f"> {TTFB_POOR_MS} ms", "metric_pass": "score >= 80"},
        how_measured="TTFB = time from sending the request until response headers arrive (including redirect hops). "
                     "Response time = until the full HTML is downloaded. One measurement per page.",
        why_it_matters="Speed affects whether visitors stay. Server response time is the first step of every page "
                       "load, and Google uses page experience signals in ranking.",
        limitations="Not Core Web Vitals (LCP/INP/CLS). Measured once, from one location, without a browser, "
                    "so results vary with network conditions. Connection reuse makes later pages look slightly faster.",
        pages=rows)
    return metric, issues
