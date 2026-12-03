"""Issue factory: builds a fully explained, evidence-backed Issue.

Every issue carries:
- root_cause: a VERIFIED technical fact observed in the crawl (e.g. "no <meta
  name=description> element in the HTML"),
- possible_causes: hypotheses clearly labelled as unverified,
- evidence: page URL, element, HTML snippet, measured vs expected value, HTTP status,
- severity + the rule that produced it (see severity.py),
- unit_ids: which scoring units this issue maps to (used by the projection).
"""
from __future__ import annotations

import hashlib
from urllib.parse import urlparse

from .models import Evidence, Issue
from .severity import classify


def _short_hash(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:10]


def path_of(url: str) -> str:
    p = urlparse(url)
    return p.path + (f"?{p.query}" if p.query else "")


def make_issue(*, metric: str, type: str, title: str, description: str, page_url: str,
               measured_value: str, expected_value: str, root_cause: str, impact: str,
               evidence: list[Evidence], element: str | None = None, possible_causes: list[str] | None = None,
               unit_ids: list[str] | None = None, before: dict | None = None,
               is_homepage: bool = False, severity_ctx: dict | None = None, key: str = "") -> Issue:
    severity, reason = classify(type, is_homepage=is_homepage, ctx=severity_ctx)
    fingerprint = f"{type}|{path_of(page_url)}|{key or element or ''}"
    return Issue(
        id=f"{type}-{_short_hash(fingerprint)}",
        fingerprint=fingerprint,
        metric=metric, type=type, title=title, description=description, page_url=page_url,
        element=element, measured_value=measured_value, expected_value=expected_value,
        root_cause=root_cause, possible_causes=possible_causes or [], impact=impact,
        severity=severity, severity_reason=reason, evidence=evidence,
        unit_ids=unit_ids or [], before=before or {},
    )
