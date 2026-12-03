"""Metric 5 - Heading structure (chosen metric; strong signal for AI search answer extraction).

Each page is one unit:
  1.0  exactly one non-empty <h1> and heading levels never skip (h2 -> h4 skips h3)
  0.5  exactly one non-empty <h1>, but levels skip (outline problem, less serious)
  0.0  missing H1 or multiple H1s
Empty headings are reported as low-severity issues (not scored).
Score = average unit value x 100. Metric passes at >= 90.
"""
from __future__ import annotations

from ..issues import make_issue
from ..models import CheckUnit, Evidence, HeadingInfo, Issue, PageData
from . import build_metric


def find_skips(headings: list[HeadingInfo]) -> list[tuple[HeadingInfo, HeadingInfo]]:
    skips = []
    for prev, cur in zip(headings, headings[1:]):
        if cur.level > prev.level + 1:
            skips.append((prev, cur))
    return skips


def proposed_outline(headings: list[HeadingInfo]) -> list[dict]:
    """Deterministic fix: keep the first h1, demote extra h1s to h2, and close level gaps."""
    out, seen_h1, prev = [], False, 0
    for h in headings:
        level = h.level
        if level == 1:
            if seen_h1:
                level = 2
            seen_h1 = True
        if prev and level > prev + 1:
            level = prev + 1
        out.append({"level": level, "text": h.text, "changed": level != h.level})
        prev = level
    return out


def analyze(pages: list[PageData], home_url: str):
    units, issues, rows = [], [], []
    for p in pages:
        is_home = p.url == home_url
        h1s = [h for h in p.headings if h.level == 1]
        non_empty_h1 = [h for h in h1s if h.text]
        skips = find_skips(p.headings)
        empty = [h for h in p.headings if not h.text]
        one_h1 = len(non_empty_h1) == 1 and len(h1s) == 1
        value = (1.0 if not skips else 0.5) if one_h1 else 0.0
        passed = value == 1.0
        unit_id = f"head::{p.url}"
        units.append(CheckUnit(id=unit_id, page_url=p.url, value=value, label="Heading structure"))
        outline = [{"level": h.level, "text": h.text} for h in p.headings]
        rows.append({"url": p.url, "h1_count": len(h1s), "skips": len(skips), "empty": len(empty),
                     "counts": {f"h{i}": sum(1 for h in p.headings if h.level == i) for i in range(1, 7)},
                     "outline": outline[:40], "pass": passed, "value": value})
        before = {"field": "headings", "outline": outline[:25], "proposed_outline": proposed_outline(p.headings)[:25],
                  "context": {"page_title": p.title, "text_excerpt": p.text_excerpt[:250]}}
        ev_outline = " > ".join(f"H{h.level}:{h.text[:30] or '(empty)'}" for h in p.headings[:12]) or "(no headings)"

        if not non_empty_h1:
            issues.append(make_issue(
                metric="headings", type="h1_missing", title="Missing H1 heading",
                description="The page has no main (H1) heading" + (" with text." if h1s else "."),
                page_url=p.url, element="<h1>", measured_value=f"{len(non_empty_h1)} non-empty H1",
                expected_value="Exactly 1 H1",
                root_cause="No non-empty <h1> element exists in the server-rendered HTML." if not h1s
                           else "An <h1> exists but contains no text (e.g. only an image/logo).",
                possible_causes=["The main title is styled text (div/span) instead of an <h1> (unverified).",
                                 "The H1 is rendered by JavaScript after load (unverified)."],
                impact="Search engines and AI assistants rely on the H1 to understand the page's main topic.",
                evidence=[Evidence(page_url=p.url, element="<h1>", measured_value=f"{len(h1s)} <h1> tags",
                                   expected_value="1", observation=f"Heading outline: {ev_outline}")],
                unit_ids=[unit_id], is_homepage=is_home, before=before))
        elif len(h1s) > 1:
            issues.append(make_issue(
                metric="headings", type="h1_multiple", title=f"{len(h1s)} H1 headings on one page",
                description="More than one H1 makes the page's main topic ambiguous.",
                page_url=p.url, element="<h1>", measured_value=f"{len(h1s)} H1 tags", expected_value="Exactly 1 H1",
                root_cause=f"The HTML contains {len(h1s)} <h1> elements: " + "; ".join(f'"{h.text[:40]}"' for h in h1s[:4]),
                possible_causes=["Components (hero, header, modal) each use an <h1> (unverified)."],
                impact="Dilutes the main-topic signal; screen-reader users get several 'main' headings.",
                evidence=[Evidence(page_url=p.url, element="<h1>", html_snippet=f"<h1>{h.text[:80]}</h1>",
                                   observation="H1 found") for h in h1s[:5]],
                unit_ids=[unit_id], is_homepage=is_home, before=before))
        if skips:
            issues.append(make_issue(
                metric="headings", type="heading_skip", title=f"Heading levels skipped ({len(skips)}x)",
                description="Heading levels jump down more than one step, breaking the document outline.",
                page_url=p.url, element="<h2>-<h6>",
                measured_value=", ".join(f"H{a.level}->H{b.level}" for a, b in skips[:5]),
                expected_value="Each level follows the previous one (H2 -> H3, not H2 -> H4)",
                root_cause=f"In document order, heading levels jump: " +
                           "; ".join(f'"{a.text[:25]}" (H{a.level}) is followed by "{b.text[:25]}" (H{b.level})' for a, b in skips[:3]),
                possible_causes=["Heading tags chosen for visual size rather than structure (unverified)."],
                impact="A broken outline makes it harder for assistive tech and AI engines to understand content sections.",
                evidence=[Evidence(page_url=p.url, element=f"<h{b.level}>", measured_value=f"H{a.level} -> H{b.level}",
                                   expected_value=f"H{a.level} -> H{a.level + 1}", observation=f'"{b.text[:60]}"')
                          for a, b in skips[:5]],
                unit_ids=[unit_id], is_homepage=False, before=before))
        if empty:
            issues.append(make_issue(
                metric="headings", type="heading_empty", title=f"{len(empty)} empty heading(s)",
                description="Heading tags with no text content.", page_url=p.url, element="<h1>-<h6>",
                measured_value=f"{len(empty)} empty", expected_value="Headings contain descriptive text",
                root_cause=f"{len(empty)} heading elements have no text after whitespace is removed.",
                possible_causes=["Heading wraps an icon or image only (unverified)."],
                impact="Screen readers announce an empty heading; adds noise to the outline.",
                evidence=[Evidence(page_url=p.url, element=f"<h{h.level}>", observation="Empty heading")
                          for h in empty[:5]], is_homepage=False))

    n = len(units)
    passing = sum(1 for u in units if u.value == 1)
    metric = build_metric(
        "headings", units,
        headline=f"{passing}/{n} pages have a correct heading structure",
        measured={"pages_analyzed": n, "pages_passing": passing,
                  "missing_h1": sum(1 for r in rows if r["h1_count"] == 0),
                  "multiple_h1": sum(1 for r in rows if r["h1_count"] > 1),
                  "pages_with_skips": sum(1 for r in rows if r["skips"])},
        thresholds={"page_pass": "exactly one non-empty H1 and no skipped levels (1.0)",
                    "partial": "one H1 but skipped levels (0.5)", "page_fail": "missing or multiple H1 (0)",
                    "metric_pass": ">= 90% of pages", "warning": ">= 70%"},
        how_measured="All h1-h6 elements are read in document order. We count H1s and check that each heading "
                     "is at most one level deeper than the previous heading.",
        why_it_matters="Headings are the outline of a page. Search engines and AI answer engines (ChatGPT, "
                       "Perplexity, Google AI Overviews) use them to find and quote the right section.",
        limitations="HTML5 technically allows several H1s; we follow the common SEO convention of one. "
                    "Visual styling is not considered.",
        pages=rows, not_applicable=n == 0)
    return metric, issues
