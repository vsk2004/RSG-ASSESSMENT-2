"""Deterministic severity classification.

Severity = base severity of the issue type, adjusted by documented modifiers.
The LLM may explain an issue but can never change its severity.

Modifiers:
- HOMEPAGE: page-level issues on the homepage go up one level (it is usually the
  most-linked, most-visited and most-shared page).
- BROKEN LINK REACH: a broken link that appears on the homepage or on 3+ pages is
  critical (users and crawlers hit it constantly).
- NEAR MISS: a title/meta length within a small margin of the range goes down one level.
- LOW COVERAGE: a page where fewer than half the content images have alt text is high.
"""
from __future__ import annotations

LEVELS = ["low", "medium", "high", "critical"]

BASE_SEVERITY: dict[str, str] = {
    "title_missing": "high",
    "title_too_short": "medium",
    "title_too_long": "medium",
    "title_duplicate": "medium",
    "title_multiple": "low",
    "meta_missing": "medium",
    "meta_too_short": "medium",
    "meta_too_long": "medium",
    "meta_duplicate": "low",
    "broken_link": "high",
    "redirect_links": "low",
    "ttfb_poor": "high",
    "ttfb_moderate": "medium",
    "img_alt_missing": "medium",
    "h1_missing": "high",
    "h1_multiple": "medium",
    "heading_skip": "low",
    "heading_empty": "low",
}

SITE_LEVEL_TYPES = {"redirect_links", "title_duplicate", "meta_duplicate", "broken_link"}


def _shift(level: str, steps: int) -> str:
    return LEVELS[max(0, min(len(LEVELS) - 1, LEVELS.index(level) + steps))]


def classify(issue_type: str, *, is_homepage: bool = False, ctx: dict | None = None) -> tuple[str, str]:
    """Return (severity, human-readable reason)."""
    ctx = ctx or {}
    level = BASE_SEVERITY.get(issue_type, "low")
    reasons = [f"Base severity for '{issue_type.replace('_', ' ')}' is {level}."]

    if issue_type == "broken_link":
        pages = ctx.get("found_on_count", 1)
        if ctx.get("on_homepage") or pages >= 3:
            level = "critical"
            reasons.append(f"Raised to critical: linked from {'the homepage' if ctx.get('on_homepage') else f'{pages} pages'}.")
    if issue_type in ("title_too_short", "title_too_long", "meta_too_short", "meta_too_long"):
        margin = 10 if issue_type.startswith("title") else 20
        if ctx.get("distance", 999) <= margin:
            level = _shift(level, -1)
            reasons.append(f"Lowered one level: only {ctx['distance']} characters outside the range.")
    if issue_type == "img_alt_missing" and ctx.get("coverage", 100) < 50:
        level = "high"
        reasons.append(f"Raised to high: only {ctx['coverage']}% of content images on this page have alt text.")
    if is_homepage and issue_type not in SITE_LEVEL_TYPES:
        level = _shift(level, +1)
        reasons.append("Raised one level: the issue is on the homepage.")
    return level, " ".join(reasons)
