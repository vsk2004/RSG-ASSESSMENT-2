"""Metric 1 - Title tag and meta description (mandatory RSG metric).

Pass rules (from the RSG brief): title 30-60 characters, meta description 70-160.
Length = number of characters after HTML entities are decoded and whitespace is
collapsed (what a user would read), counted with Python len().

Scoring: 2 units per page (title, meta). Score = % of units passing.
Duplicates and multiple <title> tags are reported as extra issues but are not part
of the score, because the RSG pass rule is about presence and length only.
"""
from __future__ import annotations

from collections import defaultdict

from ..issues import make_issue
from ..models import CheckUnit, Evidence, Issue, PageData
from . import build_metric

TITLE_MIN, TITLE_MAX = 30, 60
META_MIN, META_MAX = 70, 160


def check_length(text: str | None, lo: int, hi: int) -> tuple[bool, str, int]:
    """Returns (passed, reason_code, distance_outside_range)."""
    if not text:
        return False, "missing", 999
    n = len(text)
    if n < lo:
        return False, "too_short", lo - n
    if n > hi:
        return False, "too_long", n - hi
    return True, "ok", 0


def analyze(pages: list[PageData], home_url: str):
    units: list[CheckUnit] = []
    issues: list[Issue] = []
    rows = []
    by_title: dict[str, list[str]] = defaultdict(list)
    by_meta: dict[str, list[str]] = defaultdict(list)
    original: dict[str, str] = {}  # lowercase key -> first original text (for display)

    for p in pages:
        is_home = p.url == home_url
        t_ok, t_code, t_dist = check_length(p.title, TITLE_MIN, TITLE_MAX)
        m_ok, m_code, m_dist = check_length(p.meta_description, META_MIN, META_MAX)
        t_unit, m_unit = f"title::{p.url}", f"meta::{p.url}"
        units += [CheckUnit(id=t_unit, page_url=p.url, value=1.0 if t_ok else 0.0, label="Title length"),
                  CheckUnit(id=m_unit, page_url=p.url, value=1.0 if m_ok else 0.0, label="Meta description length")]
        t_len = len(p.title) if p.title else 0
        m_len = len(p.meta_description) if p.meta_description else 0
        rows.append({"url": p.url, "title": p.title, "title_length": t_len, "title_pass": t_ok,
                     "title_reason": t_code, "meta_description": p.meta_description, "meta_length": m_len,
                     "meta_pass": m_ok, "meta_reason": m_code, "pass": t_ok and m_ok})
        if p.title:
            by_title[p.title.lower()].append(p.url)
            original.setdefault(p.title.lower(), p.title)
        if p.meta_description:
            by_meta[p.meta_description.lower()].append(p.url)
            original.setdefault(p.meta_description.lower(), p.meta_description)

        context = {"page_title": p.title, "h1": next((h.text for h in p.headings if h.level == 1), None),
                   "text_excerpt": p.text_excerpt}
        if not t_ok:
            issues.append(_length_issue("title", t_code, t_dist, p, t_len, t_unit, is_home, context))
        if not m_ok:
            issues.append(_length_issue("meta", m_code, m_dist, p, m_len, m_unit, is_home, context))
        if p.title_count > 1:
            issues.append(make_issue(
                metric="titles_meta", type="title_multiple", title="Multiple <title> tags",
                description=f"The page contains {p.title_count} <title> elements; browsers and search engines use only one.",
                page_url=p.url, element="<title>", measured_value=f"{p.title_count} title tags",
                expected_value="Exactly 1 title tag",
                root_cause=f"The HTML <head> contains {p.title_count} <title> elements.",
                possible_causes=["Template and a plugin/CMS module both inject a title (unverified)."],
                impact="Search engines may pick a different title than intended.",
                evidence=[Evidence(page_url=p.url, element="<title>", measured_value=str(p.title_count),
                                   expected_value="1", observation="Counted <title> tags outside inline SVG.")],
                is_homepage=is_home))

    for kind, groups in (("title", by_title), ("meta", by_meta)):
        for text, urls in groups.items():
            if len(urls) < 2:
                continue
            label = "title" if kind == "title" else "meta description"
            issues.append(make_issue(
                metric="titles_meta", type=f"{kind}_duplicate", title=f"Duplicate {label} on {len(urls)} pages",
                description=f"{len(urls)} pages share the same {label}, so search results cannot tell them apart.",
                page_url=urls[0], element=f"<{'title' if kind == 'title' else 'meta name=description'}>",
                measured_value=f"Identical on {len(urls)} pages", expected_value="Unique per page",
                root_cause=f"The exact same {label} text is present on {len(urls)} crawled pages.",
                possible_causes=["A shared page template sets a default value (unverified)."],
                impact="Pages compete with each other in search and users cannot see which result is which.",
                evidence=[Evidence(page_url=u, measured_value=original[text][:160], observation=f"Same {label} text") for u in urls[:10]],
                key=text[:60], before={"field": kind, "current": original[text], "pages": urls}))

    title_pass = sum(1 for r in rows if r["title_pass"])
    meta_pass = sum(1 for r in rows if r["meta_pass"])
    n = len(rows)
    metric = build_metric(
        "titles_meta", units,
        headline=f"{title_pass}/{n} titles and {meta_pass}/{n} meta descriptions within range",
        measured={"pages_analyzed": n, "titles_passing": title_pass, "meta_passing": meta_pass,
                  "missing_titles": sum(1 for r in rows if r["title_reason"] == "missing"),
                  "missing_meta": sum(1 for r in rows if r["meta_reason"] == "missing"),
                  "duplicate_title_groups": sum(1 for v in by_title.values() if len(v) > 1),
                  "duplicate_meta_groups": sum(1 for v in by_meta.values() if len(v) > 1)},
        thresholds={"title_chars": f"{TITLE_MIN}-{TITLE_MAX}", "meta_chars": f"{META_MIN}-{META_MAX}",
                    "metric_pass": "100% of checks pass", "warning": ">= 80%"},
        how_measured="For each crawled page, the first <title> (ignoring <title> inside SVG) and the first "
                     "<meta name=\"description\"> are extracted; whitespace is collapsed and characters counted.",
        why_it_matters="The title and description are what people see in search results. A clear, well-sized "
                       "title and description help searchers choose your page and let you control the message.",
        limitations="Character count is a proxy: Google truncates by pixel width (~600px), not exact characters.",
        pages=rows, not_applicable=n == 0)
    return metric, issues


def _length_issue(kind: str, code: str, dist: int, p: PageData, length: int, unit_id: str,
                  is_home: bool, context: dict) -> Issue:
    is_title = kind == "title"
    label = "title" if is_title else "meta description"
    lo, hi = (TITLE_MIN, TITLE_MAX) if is_title else (META_MIN, META_MAX)
    current = p.title if is_title else p.meta_description
    element = "<title>" if is_title else '<meta name="description">'
    expected = f"{lo}-{hi} characters"
    if code == "missing":
        title = f"Missing {label}"
        root = (f"The page HTML has no <title> element, or it is empty." if is_title
                else 'The page HTML does not contain a <meta name="description"> element (or its content is empty).')
        tag_count = p.title_count if is_title else p.meta_description_count
        measured = "Present but empty" if tag_count else "Not present"
        impact = ("Search engines will invent a title from page content; the page is much harder to identify in results."
                  if is_title else
                  "Search engines generate their own snippet, so you lose control over how the page is described in results.")
        possible = ["The page template does not output this tag (unverified).",
                    "The tag may be added by JavaScript after load, which crawlers may not see (unverified)."]
    else:
        short = code == "too_short"
        title = f"{label.capitalize()} too {'short' if short else 'long'} ({length} chars)"
        root = f"The {label} is {length} characters, which is {dist} characters {'below' if short else 'above'} the {expected} rule."
        measured = f"{length} characters"
        impact = ("A short " + label + " misses the chance to describe the page and include relevant keywords."
                  if short else
                  "A long " + label + " is likely to be cut off in search results, hiding the end of the message.")
        possible = []
    return make_issue(
        metric="titles_meta", type=f"{kind}_{code}", title=title,
        description=f"{label.capitalize()} {'is missing' if code == 'missing' else 'is outside the ' + expected + ' rule'} on this page.",
        page_url=p.url, element=element, measured_value=measured, expected_value=expected,
        root_cause=root, possible_causes=possible, impact=impact,
        evidence=[Evidence(page_url=p.url, element=element,
                           html_snippet=(f"<title>{current}</title>" if is_title else f'<meta name="description" content="{current}">') if current else None,
                           measured_value=measured, expected_value=expected, http_status=p.status_code,
                           observation=f"Extracted from server HTML of {p.final_url or p.url}")],
        unit_ids=[unit_id], is_homepage=is_home, severity_ctx={"distance": dist},
        before={"field": kind, "current": current, "length": length, "context": context})
