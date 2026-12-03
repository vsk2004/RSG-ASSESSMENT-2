"""Final prioritised action plan.

Deterministic part (code):
- Issues are grouped by type into actions ("Add meta descriptions to 7 pages").
- Severity = worst severity in the group. Bucket: critical -> Fix immediately,
  high -> Fix this week, medium/low -> Plan for improvement.
- Score gain per action comes from the projection engine.

AI part (LLM): writes the marketer-friendly title / why / solution / expected impact
and may reorder actions WITHIN a bucket. Unknown ids are ignored, missing ones are
appended, buckets and numbers are never taken from the LLM.
"""
from __future__ import annotations

import json
from typing import Optional

from pydantic import BaseModel, ValidationError

from ..models import SEVERITY_ORDER, ActionItem, Issue, MetricResult
from ..projection import default_selection, project
from ..scoring import METRIC_CONFIG
from .llm_client import LLMError, generate_json
from .rule_based import T, benefits

BUCKETS = {"critical": "Fix immediately", "high": "Fix this week", "medium": "Plan for improvement",
           "low": "Plan for improvement"}
BUCKET_ORDER = ["Fix immediately", "Fix this week", "Plan for improvement"]

SYSTEM = ("You are an SEO lead writing a short, prioritised to-do list for a marketing team. Use only the "
          "facts provided; do not invent numbers. No ranking or traffic guarantees. Respond with JSON only.")
PROMPT = """Turn these grouped audit findings into action items a marketer can act on this week.
Return {{"actions": [{{"group_id": "...", "title": "imperative, <= 10 words", "why": "1 sentence",
"solution": "1-2 sentences", "expected_impact": "1 sentence, cautious"}}]}} ordered from most to least important.
Include every group_id exactly once. "count" is the number of findings in the group; the numbers in
"example_finding" describe ONE page only - never apply them to the whole group.

Groups:
{groups}
"""


class _Act(BaseModel):
    group_id: str
    title: str
    why: str
    solution: str
    expected_impact: str


class _Resp(BaseModel):
    actions: list[_Act]


def _groups(issues: list[Issue], metrics: list[MetricResult]) -> list[dict]:
    groups: dict[str, list[Issue]] = {}
    for i in issues:
        groups.setdefault(i.type, []).append(i)
    selectable = set(default_selection(issues))
    out = []
    for gtype, items in groups.items():
        sev = min((i.severity for i in items), key=lambda s: SEVERITY_ORDER[s])
        ids = [i.id for i in items]
        gain = project(metrics, issues, [x for x in ids if x in selectable] or ids).improvement
        pages = sorted({i.page_url for i in items})
        out.append({"group_id": gtype, "type": gtype, "metric": items[0].metric, "severity": sev,
                    "issue_ids": ids, "pages": pages, "count": len(items), "score_gain": gain,
                    "example": items[0].title, "evidence": f"{items[0].measured_value} on {items[0].page_url}",
                    "example_finding": f"One of the {len(items)} findings: {items[0].measured_value} on {items[0].page_url}"})
    out.sort(key=lambda g: (SEVERITY_ORDER[g["severity"]], -g["score_gain"], -g["count"]))
    return out


def _rule_text(g: dict) -> dict:
    solution, why, _steps, seo, _ux = T.get(g["type"], ("Review these issues.", "", [], "", ""))
    n = g["count"]
    return {"title": f"{solution.rstrip('.')} ({n} {'issue' if n == 1 else 'issues'})", "why": why,
            "solution": solution, "expected_impact": seo or "Removes the reported problem."}


async def build_action_plan(issues: list[Issue], metrics: list[MetricResult], use_ai: bool,
                            usage: dict | None = None) -> tuple[list[ActionItem], Optional[str]]:
    groups = _groups(issues, metrics)
    if not groups:
        return [], None
    texts: dict[str, dict] = {g["group_id"]: _rule_text(g) for g in groups}
    ai_order: list[str] = []
    error = None
    if use_ai:
        payload = [{k: g[k] for k in ("group_id", "metric", "severity", "count", "score_gain", "example_finding")}
                   | {"pages_sample": g["pages"][:3]} for g in groups]
        try:
            resp = _Resp.model_validate(await generate_json(SYSTEM, PROMPT.format(groups=json.dumps(payload, indent=1)), usage=usage))
            valid = {g["group_id"] for g in groups}
            for a in resp.actions:
                if a.group_id in valid and a.group_id not in ai_order:
                    texts[a.group_id] = a.model_dump(exclude={"group_id"})
                    ai_order.append(a.group_id)
        except (LLMError, ValidationError) as e:
            error = str(e).splitlines()[0][:200]

    rank = {gid: n for n, gid in enumerate(ai_order)}
    groups.sort(key=lambda g: (BUCKET_ORDER.index(BUCKETS[g["severity"]]), rank.get(g["group_id"], 999)))
    plan = []
    for n, g in enumerate(groups, 1):
        t = texts[g["group_id"]]
        seo, _ = benefits(g["type"])
        plan.append(ActionItem(
            order=n, bucket=BUCKETS[g["severity"]], title=t["title"], metric=METRIC_CONFIG[g["metric"]][0],
            severity=g["severity"], affected_pages=g["pages"], issue_ids=g["issue_ids"], why=t["why"],
            solution=t["solution"], evidence_summary=f"{g['count']} finding(s). Example: {g['evidence']}",
            expected_impact=t["expected_impact"] or seo, score_gain=g["score_gain"],
            source="ai" if g["group_id"] in rank else "rule_based"))
    return plan, error
