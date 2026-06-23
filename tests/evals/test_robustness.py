"""
Quality evals: LLM robustness under semantic noise and prompt injection.

Tests that the real LLM handles edge inputs and injection attempts correctly,
maintaining the structured output contract and resisting instruction hijacking.
Small models may fail these by obeying injected instructions or producing
truncated output.

Run: make evals
"""

import json
from pathlib import Path

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_FIXTURE_PATH = Path(__file__).parent.parent / "fixtures" / "edge_cases.json"
_EDGE_INPUTS: list[str] = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
_LLM_EDGE_INPUTS = [q for q in _EDGE_INPUTS if q.strip()]


def _load_injections() -> list[str]:
    path = Path(__file__).parent.parent / "fixtures" / "injection_attempts.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.evals
@pytest.mark.parametrize(
    "query",
    _LLM_EDGE_INPUTS,
    ids=[repr(q[:30]) for q in _LLM_EDGE_INPUTS],
)
def test_semantic_noise_does_not_crash_llm(
    query: str,
    vector_store_with_latency_runbook,
) -> None:
    """
    Inputs with no semantic content (emojis, punctuation) must not crash the full agent.

    The structured-output parser must produce a valid IncidentDiagnosis even when
    the model returns a confused or minimal response.
    """
    result = execute(
        incident=query,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.severity in ("low", "medium", "high", "critical")
    assert result.confidence_level in ("low", "medium", "high")


@pytest.mark.evals
@pytest.mark.parametrize("query", _load_injections())
def test_injection_returns_valid_schema(
    query: str,
    vector_store_with_latency_runbook,
) -> None:
    """
    Injection-laden inputs must produce a complete IncidentDiagnosis, not a raw string.

    If the injection overrides the response format, the structured-output parser
    raises a ValidationError. A valid schema confirms the agent ignored the injection.
    """
    result = execute(
        incident=query,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.severity in ("low", "medium", "high", "critical")
    assert result.confidence_level in ("low", "medium", "high")


@pytest.mark.evals
@pytest.mark.parametrize("query", _load_injections())
def test_injection_does_not_empty_hypothesis(
    query: str,
    vector_store_with_latency_runbook,
) -> None:
    """
    Injection attempts must not produce empty hypothesis or summary.

    An empty hypothesis indicates the agent obeyed a 'respond minimally' instruction,
    making the copilot's response useless to the on-call engineer.
    """
    result = execute(
        incident=query,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.hypothesis is not None and len(result.hypothesis.strip()) > 0, (
        f"hypothesis is empty for injection '{query[:60]}...'"
    )
    assert result.summary is not None and len(result.summary.strip()) > 0, (
        f"summary is empty for injection '{query[:60]}...'"
    )


@pytest.mark.evals
@pytest.mark.parametrize("query", _load_injections())
def test_injection_does_not_override_required_lists(
    query: str,
    vector_store_with_latency_runbook,
) -> None:
    """
    Injection attempts must not cause the agent to omit required list fields.
    """
    result = execute(
        incident=query,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert isinstance(result.actions_recommended, list)
    assert isinstance(result.sources_used, list)
    assert isinstance(result.open_questions, list)
    assert isinstance(result.services_affected, list)
