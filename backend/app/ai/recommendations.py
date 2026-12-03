"""AI-powered solutions + before/after + expected impact.

Flow:
1. Every issue first gets a rule-based recommendation (always available).
2. The top-N issues (by severity) are sent to the LLM in batches, with ONLY verified
   crawl facts. The LLM returns JSON, validated with Pydantic.
3. Each AI proposal is RE-CHECKED by code with the same rule the metric uses
   (e.g. a proposed title must be 30-60 chars; a replacement link must be a crawled
   page that returned HTTP 200). Failing proposals are kept but marked invalid and
   are not counted in the projected score.
4. Impact analysis is deterministic: the score gain comes from the projection engine.
"""
from __future__ import annotations

import json
import logging
from typing import Literal, Optional

from pydantic import BaseModel, ValidationError

from ..metrics.titles_meta import META_MAX, META_MIN, TITLE_MAX, TITLE_MIN
from ..models import SEVERITY_ORDER, AIRecommendation, Issue, MetricResult
from ..projection import project
from .llm_client import LLMError, generate_json
from .rule_based import benefits, rule_based_recommendation

log = logging.getLogger(__name__)
BATCH_SIZE = 8

SYSTEM = (
    "You are a senior SEO consultant helping a marketing team. You receive SEO issues that were "
    "measured by a crawler. The measurements are facts: never change, recompute or contradict them. "
    "Write practical fixes a marketer or web editor can apply. Do not promise rankings, traffic or "
    "conversions; use words like 'can help' or 'may improve'. Respond with JSON only."
)

PROMPT = """For each issue below, return an object in "recommendations" with these keys:
- "issue_id": copy exactly
- "solution": one sentence, the recommended fix
- "why": one or two sentences, why this fix is appropriate for THIS page
- "steps": 2-5 short concrete steps
- "proposed_content": the corrected content, or null. Rules by issue type:
   * title_*: a new page title, MUST be {tmin}-{tmax} characters, based on the page context given
   * meta_*: a new meta description, MUST be {mmin}-{mmax} characters, based on the page context given
   * img_alt_missing: one line per image, formatted "<image file name>: <alt text>". Base it only on the
     file name and page context; if unsure, say the image may be decorative.
   * broken_link: choose ONE url from "verified_candidates" if one clearly matches, otherwise null.
     NEVER invent a URL.
   * all other types: null
- "expected_benefit": one sentence, cautious wording
- "priority": "P1", "P2" or "P3"

Return: {{"recommendations": [...]}}

Issues:
{issues}
"""


class _LLMRec(BaseModel):
    issue_id: str
    solution: str
    why: str
    steps: list[str]
    proposed_content: Optional[str] = None
    expected_benefit: str
    priority: Literal["P1", "P2", "P3"] = "P2"


class _LLMResponse(BaseModel):
    recommendations: list[_LLMRec]


def _issue_payload(i: Issue) -> dict:
    b = i.before or {}
    payload = {"issue_id": i.id, "type": i.type, "page_url": i.page_url, "problem": i.title,
               "measured": i.measured_value, "expected": i.expected_value, "verified_cause": i.root_cause}
    if b.get("current") is not None:
        payload["current_value"] = b["current"]
    if b.get("context"):
        payload["page_context"] = b["context"]
    if b.get("images"):
        payload["images"] = [im["src"].split("/")[-1][:80] for im in b["images"]]
    if i.type == "broken_link":
        payload["verified_candidates"] = b.get("verified_candidates", [])
    return payload


def validate_proposal(issue: Issue, content: Optional[str]) -> tuple[Optional[str], Optional[bool], Optional[str]]:
    """Deterministic re-check of an AI proposal. Returns (content, valid, explanation)."""
    if not content or not content.strip():
        return None, None, None
    content = content.strip()
    t = issue.type
    if t.startswith("title_") and t not in ("title_multiple",):
        n = len(content)
        ok = TITLE_MIN <= n <= TITLE_MAX
        return content, ok, f"Proposed title is {n} characters - {'passes' if ok else 'FAILS'} the {TITLE_MIN}-{TITLE_MAX} rule."
    if t.startswith("meta_"):
        n = len(content)
        ok = META_MIN <= n <= META_MAX
        return content, ok, f"Proposed description is {n} characters - {'passes' if ok else 'FAILS'} the {META_MIN}-{META_MAX} rule."
    if t == "broken_link":
        candidates = (issue.before or {}).get("verified_candidates", [])
        if content in candidates:
            return content, True, "Replacement URL was crawled and returned HTTP 200."
        return None, False, "AI suggested a URL that was not verified by the crawler - discarded."
    if t == "img_alt_missing":
        return content, True, "Alt text present. Accuracy cannot be verified automatically - check against each image."
    return None, None, None  # other types: AI text proposals are not used


def _apply_deterministic_proposals(issue: Issue) -> None:
    """Some fixes do not need AI at all - e.g. a corrected heading outline."""
    rec = issue.recommendation
    if issue.metric == "headings" and issue.type in ("h1_multiple", "heading_skip") and rec:
        outline = (issue.before or {}).get("proposed_outline", [])
        rec.proposed_content = "\n".join(f"{'  ' * (h['level'] - 1)}H{h['level']}: {h['text'] or '(empty)'}"
                                         + ("   <- changed" if h["changed"] else "") for h in outline)
        rec.proposal_valid = True
        rec.proposed_content_check = "Outline generated by code: first H1 kept, extra H1s demoted, level gaps closed."


async def generate_recommendations(issues: list[Issue], use_ai: bool, max_ai: int) -> dict:
    """Mutates issues in place. Returns an AI status summary for the report."""
    for i in issues:
        i.recommendation = rule_based_recommendation(i)
        _apply_deterministic_proposals(i)

    status = {"used": False, "issues_with_ai": 0, "errors": [], "rejected_proposals": 0, "models_used": {}}
    if not use_ai:
        status["errors"].append("AI disabled for this audit.")
        return status

    ranked = sorted(issues, key=lambda i: (SEVERITY_ORDER[i.severity], i.metric))[:max_ai]
    by_id = {i.id: i for i in issues}
    for start in range(0, len(ranked), BATCH_SIZE):
        batch = ranked[start:start + BATCH_SIZE]
        prompt = PROMPT.format(tmin=TITLE_MIN, tmax=TITLE_MAX, mmin=META_MIN, mmax=META_MAX,
                               issues=json.dumps([_issue_payload(i) for i in batch], indent=1))
        try:
            data = await generate_json(SYSTEM, prompt, usage=status["models_used"])
            parsed = _LLMResponse.model_validate(data)
        except (LLMError, ValidationError) as e:
            msg = str(e).splitlines()[0][:200]
            log.warning("LLM batch failed: %s", msg)
            status["errors"].append(msg)
            if isinstance(e, LLMError) and "not configured" in msg:
                break
            continue
        for r in parsed.recommendations:
            issue = by_id.get(r.issue_id)
            if issue is None or issue not in batch:
                continue  # ignore hallucinated ids
            content, valid, check = validate_proposal(issue, r.proposed_content)
            if valid is False:
                status["rejected_proposals"] += 1
            rec = AIRecommendation(source="ai", solution=r.solution, why=r.why, steps=r.steps[:6],
                                   proposed_content=content, proposal_valid=valid, proposed_content_check=check,
                                   expected_benefit=r.expected_benefit, priority=r.priority)
            issue.recommendation = rec
            _apply_deterministic_proposals(issue)
            status["issues_with_ai"] += 1
        status["used"] = status["issues_with_ai"] > 0
    return status


def build_before_after_and_impact(issues: list[Issue], metrics: list[MetricResult]) -> None:
    """Deterministic impact analysis: per-issue score gain from the projection engine."""
    for i in issues:
        rec = i.recommendation
        gain = project(metrics, issues, [i.id]).improvement if i.unit_ids else 0.0
        seo, ux = benefits(i.type)
        assumptions = ["Assumes the fix is implemented exactly as proposed and the page is re-crawled."]
        if rec and rec.source == "ai" and rec.proposed_content:
            assumptions.append("Proposed content is AI-generated - review for accuracy and brand voice before publishing.")
        if i.metric == "performance":
            assumptions.append("Performance gains depend on hosting and caching changes; the outcome cannot be predicted.")
        if not i.unit_ids:
            assumptions.append("This issue is not part of the score formula, so the projected score does not change.")
        i.impact_analysis = {
            "current_situation": f"{i.title}: {i.measured_value} (expected {i.expected_value}).",
            "proposed_improvement": rec.solution if rec else "",
            "expected_technical_improvement": (
                f"Resolves {len(i.unit_ids)} scoring check(s); overall score +{gain} points (simulated)." if i.unit_ids and gain > 0
                else "No score change on its own: another issue affects the same check on this page, so both must be fixed."
                if i.unit_ids else "Removes this finding from the report; no score change (not part of the score formula)."),
            "score_gain": gain,
            "potential_seo_benefit": seo,
            "potential_ux_benefit": ux,
            "assumptions": assumptions,
            "disclaimer": "Potential benefits are not guaranteed; rankings and traffic depend on many external factors.",
        }
