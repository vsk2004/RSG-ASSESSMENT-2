"""LLM handling: failures fall back to rule-based text; AI proposals are re-checked by code."""
import asyncio

from app.ai import action_plan, recommendations
from app.ai.llm_client import LLMError, _parse_json
from app.issues import make_issue
from app.models import Evidence


def issue(type_, metric="titles_meta", before=None, unit=True):
    return make_issue(metric=metric, type=type_, title=type_, description="", page_url="https://a.test/",
                      measured_value="", expected_value="", root_cause="", impact="",
                      evidence=[Evidence(page_url="https://a.test/")], unit_ids=["u1"] if unit else [],
                      before=before or {}, key=type_)


def test_llm_failure_falls_back_to_rule_based(monkeypatch):
    async def boom(*a, **k):
        raise LLMError("LLM request timed out")
    monkeypatch.setattr(recommendations, "generate_json", boom)
    issues = [issue("meta_missing")]
    status = asyncio.run(recommendations.generate_recommendations(issues, use_ai=True, max_ai=10))
    assert issues[0].recommendation.source == "rule_based"
    assert issues[0].recommendation.steps
    assert status["used"] is False and "timed out" in status["errors"][0]


def test_invalid_llm_json_is_rejected():
    try:
        _parse_json("Sure! Here is your JSON: {oops")
        assert False, "should raise"
    except LLMError:
        pass
    assert _parse_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_ai_proposals_are_rechecked_by_code(monkeypatch):
    title_issue = issue("title_too_long")
    link_issue = issue("broken_link", metric="broken_links",
                       before={"verified_candidates": ["https://a.test/pricing"]})

    async def fake_llm(*a, **k):
        return {"recommendations": [
            {"issue_id": title_issue.id, "solution": "s", "why": "w", "steps": ["a"], "expected_benefit": "b",
             "priority": "P2", "proposed_content": "This proposed title is far too long to pass the sixty character rule"},
            {"issue_id": link_issue.id, "solution": "s", "why": "w", "steps": ["a"], "expected_benefit": "b",
             "priority": "P1", "proposed_content": "https://a.test/invented-page"},
            {"issue_id": "hallucinated-id", "solution": "s", "why": "w", "steps": [], "expected_benefit": "b"},
        ]}
    monkeypatch.setattr(recommendations, "generate_json", fake_llm)
    status = asyncio.run(recommendations.generate_recommendations([title_issue, link_issue], True, 10))
    assert title_issue.recommendation.source == "ai"
    assert title_issue.recommendation.proposal_valid is False          # too long -> flagged
    assert link_issue.recommendation.proposed_content is None          # invented URL discarded
    assert status["rejected_proposals"] == 2 and status["issues_with_ai"] == 2


def test_action_plan_buckets_are_deterministic_even_if_llm_fails(monkeypatch):
    async def boom(*a, **k):
        raise LLMError("HTTP 500")
    monkeypatch.setattr(action_plan, "generate_json", boom)
    issues = [issue("title_missing"), issue("heading_skip", metric="headings")]
    issues[0].severity = "critical"
    plan, err = asyncio.run(action_plan.build_action_plan(issues, [], use_ai=True))
    assert err == "HTTP 500"
    assert [a.bucket for a in plan] == ["Fix immediately", "Plan for improvement"]
    assert all(a.source == "rule_based" for a in plan)


def test_llm_retries_when_provider_is_overloaded(monkeypatch):
    # Real case: Gemini answered 503 "high demand" during development.
    import httpx
    from app.ai import llm_client
    from app.config import settings
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(llm_client, "RETRY_WAITS", (0, 0))
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(503, json={"error": {"message": "high demand"}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await llm_client.generate_json("s", "p", client=c)
    assert asyncio.run(go()) == {"ok": True} and len(calls) == 3


def _gemini_env(monkeypatch):
    from app.ai import llm_client
    from app.config import settings
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "gemini_model", "main-model")
    monkeypatch.setattr(settings, "gemini_fallback_models", ["backup-model"])
    monkeypatch.setattr(llm_client, "RETRY_WAITS", (0,))
    return llm_client


def _run(llm_client, handler, usage=None):
    import httpx
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await llm_client.generate_json("s", "p", client=c, usage=usage)
    return asyncio.run(go())


def test_overloaded_model_falls_back_to_next_model(monkeypatch):
    import httpx
    llm_client = _gemini_env(monkeypatch)
    ok = {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]}
    handler = lambda req: (httpx.Response(503, json={"error": {"message": "high demand"}})
                           if "main-model" in req.url.path else httpx.Response(200, json=ok))
    usage = {}
    assert _run(llm_client, handler, usage) == {"ok": True}
    assert usage == {"backup-model": 1}  # the report can say which model really answered


def test_invalid_key_does_not_try_fallback_models(monkeypatch):
    import httpx
    llm_client = _gemini_env(monkeypatch)
    seen = []
    def handler(req):
        seen.append(req.url.path)
        return httpx.Response(401, json={"error": {"message": "API key not valid"}})
    try:
        _run(llm_client, handler)
        assert False, "should raise"
    except llm_client.LLMError as e:
        assert "401" in str(e)
    assert len(seen) == 1
