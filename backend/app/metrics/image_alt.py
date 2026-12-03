"""Metric 4 - Image alt text coverage (chosen metric; also an AI-search/accessibility signal).

Each <img> is one unit:
- alt attribute with text                      -> covered (1)
- alt="" / role=presentation / aria-hidden=true -> decorative, deliberately hidden (1)
- alt attribute missing entirely                -> NOT covered (0)
Coverage % = covered / total. Good >= 95%, average 80-95%, poor < 80%.
"""
from __future__ import annotations

from ..issues import make_issue
from ..models import CheckUnit, Evidence, Issue, PageData
from . import build_metric

GOOD, AVERAGE = 95, 80


def analyze(pages: list[PageData], home_url: str):
    units, issues, rows = [], [], []
    total = with_alt = decorative = missing = 0
    for p in pages:
        page_missing = []
        for i, img in enumerate(p.images):
            unit_id = f"img::{p.url}::{i}"
            ok = img.alt is not None or img.decorative
            units.append(CheckUnit(id=unit_id, page_url=p.url, value=1.0 if ok else 0.0, label=img.src[-80:]))
            total += 1
            if img.decorative:
                decorative += 1
            elif img.alt:
                with_alt += 1
            if not ok:
                missing += 1
                page_missing.append((unit_id, img))
        if not p.images:
            continue
        coverage = round(100 * (len(p.images) - len(page_missing)) / len(p.images), 1)
        rows.append({"url": p.url, "images": len(p.images), "missing_alt": len(page_missing), "coverage": coverage,
                     "missing": [{"src": img.src, "snippet": img.snippet} for _, img in page_missing[:20]]})
        if page_missing:
            content_imgs = [im for im in p.images if not im.decorative]
            content_cov = round(100 * (len(content_imgs) - len(page_missing)) / len(content_imgs), 1) if content_imgs else 100
            issues.append(make_issue(
                metric="image_alt", type="img_alt_missing",
                title=f"{len(page_missing)} image(s) missing alt text",
                description=f"{len(page_missing)} of {len(p.images)} images on this page have no alt attribute.",
                page_url=p.url, element="<img>",
                measured_value=f"{coverage}% coverage ({len(page_missing)} missing)",
                expected_value=f">= {GOOD}% coverage",
                root_cause=f"{len(page_missing)} <img> elements in the HTML have no alt attribute at all.",
                possible_causes=["Images inserted by a CMS or component that does not require alt text (unverified)."],
                impact="Screen-reader users cannot understand these images, and search/AI engines lose context about them.",
                evidence=[Evidence(page_url=p.url, element="<img>", html_snippet=img.snippet,
                                   measured_value="alt attribute missing", expected_value='alt="description" or alt="" if decorative',
                                   observation=f"Image source: {img.src}") for _, img in page_missing[:8]],
                unit_ids=[uid for uid, _ in page_missing], is_homepage=p.url == home_url,
                severity_ctx={"coverage": content_cov},
                before={"field": "alt", "images": [{"src": img.src, "snippet": img.snippet} for _, img in page_missing[:5]],
                        "context": {"page_title": p.title, "text_excerpt": p.text_excerpt[:250]}}))

    coverage = round(100 * (total - missing) / total, 1) if total else None
    band = None if coverage is None else "good" if coverage >= GOOD else "average" if coverage >= AVERAGE else "poor"
    metric = build_metric(
        "image_alt", units,
        headline=(f"{coverage}% alt coverage ({missing} of {total} images missing alt)" if total
                  else "No <img> elements found on crawled pages"),
        measured={"total_images": total, "with_descriptive_alt": with_alt, "decorative": decorative,
                  "missing_alt": missing, "coverage_pct": coverage, "band": band,
                  "pages_with_missing": sum(1 for r in rows if r["missing_alt"])},
        thresholds={"good": f">= {GOOD}%", "average": f"{AVERAGE}-{GOOD}%", "poor": f"< {AVERAGE}%"},
        how_measured="Every <img> in the server HTML is checked for an alt attribute. alt=\"\" or "
                     "role=presentation/aria-hidden=true counts as intentionally decorative (acceptable).",
        why_it_matters="Alt text makes images understandable to blind users and gives search engines and AI "
                       "assistants a text description of visual content (product screenshots, diagrams).",
        limitations="Cannot judge whether existing alt text is accurate. CSS background images, inline SVG and "
                    "images loaded by JavaScript are not counted.",
        pages=rows, not_applicable=total == 0)
    return metric, issues
