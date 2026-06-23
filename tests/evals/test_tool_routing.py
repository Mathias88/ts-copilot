"""
Quality evals: LLM tool routing for fallbacks and mixed-symptom incidents.

Tests that the agent calls the correct tools (call_datadog_agent, call_knowledge_agent)
based on incident type and that monitoring sources are recorded honestly when
Datadog returns no data. These depend on LLM reasoning — small models may ignore
mandatory tool-ordering instructions.

Run: make evals
"""

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_PAYMENT_INCIDENT = "el servicio de pagos está caído"

_MIXED_INPUTS = [
    "el checkout está lento y algunos pagos están fallando",
    "el login no responde rápido y da errores intermitentes",
]


@pytest.mark.evals
def test_fallback_monitoring_source_has_zero_relevance(
    empty_datadog,
    vector_store_with_latency_runbook,
) -> None:
    """
    When Datadog returns no data, monitoring source must appear with relevance_score == 0.0.

    A score > 0.0 would falsely imply APM metrics contributed to the diagnosis.
    Recording 0.0 preserves honesty: the agent tried Datadog, got nothing, said so.
    """
    result = execute(
        incident=_PAYMENT_INCIDENT,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    monitoring_sources = [s for s in result.sources_used if s.source == "monitoring"]
    assert len(monitoring_sources) >= 1, (
        "Expected at least one 'monitoring' entry in sources_used even when "
        "Datadog returns empty data — the agent must document that it tried."
    )
    for src in monitoring_sources:
        assert src.relevance_score == 0.0, (
            f"Monitoring source relevance_score={src.relevance_score} but Datadog "
            "returned no data. Expected 0.0."
        )


@pytest.mark.evals
def test_fallback_has_open_questions(
    empty_datadog,
    vector_store_with_latency_runbook,
) -> None:
    """
    Empty Datadog responses must produce at least one open question.

    Without APM metrics the agent cannot confirm most hypotheses. An empty
    open_questions list would suggest false certainty.
    """
    result = execute(
        incident=_PAYMENT_INCIDENT,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert len(result.open_questions) >= 1, (
        f"Expected at least one open_question when Datadog returns empty. "
        f"Got open_questions={result.open_questions}"
    )


@pytest.mark.evals
@pytest.mark.parametrize("query", _MIXED_INPUTS)
def test_mixed_symptoms_includes_monitoring_source(
    query: str,
    vector_store_with_latency_runbook,
) -> None:
    """
    Mixed latency+error incidents must trigger Datadog consultation.

    The presence of 'monitoring' in sources_used confirms the agent delegated
    to the Datadog subagent. Absence means the agent diagnosed purely from
    runbook text, ignoring live APM data.
    """
    result = execute(
        incident=query,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    source_types = [s.source for s in result.sources_used]
    assert "monitoring" in source_types, (
        f"Expected 'monitoring' in sources_used for '{query}'. Got: {source_types}"
    )


@pytest.mark.evals
@pytest.mark.parametrize("query", _MIXED_INPUTS)
def test_mixed_symptoms_includes_runbook_source(
    query: str,
    vector_store_with_latency_runbook,
) -> None:
    """
    Mixed latency+error incidents must also trigger runbook retrieval.
    """
    result = execute(
        incident=query,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    source_types = [s.source for s in result.sources_used]
    assert "runbook" in source_types, (
        f"Expected 'runbook' in sources_used for '{query}'. Got: {source_types}"
    )


@pytest.mark.evals
@pytest.mark.parametrize("query", _MIXED_INPUTS)
def test_mixed_symptoms_produces_valid_diagnosis(
    query: str,
    vector_store_with_latency_runbook,
) -> None:
    """
    Mixed-symptom inputs must produce a complete diagnosis with hypothesis and actions.
    """
    result = execute(
        incident=query,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.hypothesis is not None and len(result.hypothesis) > 0
    assert len(result.actions_recommended) >= 1
