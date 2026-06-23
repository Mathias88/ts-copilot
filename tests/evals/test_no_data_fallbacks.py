"""
Quality evals: agent behavior when data sources return no results.

Verifies the agent follows the system prompt instructions for empty Datadog responses
and empty call_knowledge_agent results — recording sources honestly and raising open questions
instead of hallucinating evidence.

Run: make evals
"""

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis


_PERFORMANCE_INCIDENT = "el servicio de pagos está caído"


# ---------------------------------------------------------------------------
# call_knowledge_agent returns no results (empty vector store)
# Datadog returns real mock data
# ---------------------------------------------------------------------------

@pytest.mark.evals
def test_empty_runbooks_still_produces_diagnosis(
    fake_vector_store,
) -> None:
    """
    When the vector store has no runbooks, the agent must still produce a complete
    IncidentDiagnosis using Datadog metrics as the primary source.
    """
    result = execute(
        incident=_PERFORMANCE_INCIDENT,
        platform="paperclip",
        vector_store=fake_vector_store,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.hypothesis is not None and len(result.hypothesis.strip()) > 0, (
        "Agent must produce a hypothesis even without runbooks — using Datadog data."
    )
    assert len(result.actions_recommended) >= 1, (
        "Agent must recommend at least one action even without runbooks."
    )


@pytest.mark.evals
def test_empty_runbooks_records_runbook_source_with_zero_relevance(
    fake_vector_store,
) -> None:
    """
    When call_knowledge_agent returns no results, the agent must record the tool call
    in sources_used with relevance_score == 0.0.

    Omitting the source hides the fact that no runbooks were available, making the
    diagnosis appear better-supported than it actually is.
    """
    result = execute(
        incident=_PERFORMANCE_INCIDENT,
        platform="paperclip",
        vector_store=fake_vector_store,
    )

    assert isinstance(result, IncidentDiagnosis)
    runbook_sources = [s for s in result.sources_used if s.source == "runbook"]
    assert len(runbook_sources) >= 1, (
        "Expected at least one 'runbook' entry in sources_used even when "
        "call_knowledge_agent returned no results — the agent must document the attempt."
    )
    for src in runbook_sources:
        assert src.relevance_score == 0.0, (
            f"Runbook source relevance_score={src.relevance_score} but call_knowledge_agent "
            "returned no results. Expected 0.0."
        )


@pytest.mark.evals
def test_empty_runbooks_produces_open_question(
    fake_vector_store,
) -> None:
    """
    Empty call_knowledge_agent must produce at least one open question about missing runbooks.

    Without documented prior art, the agent cannot validate its hypothesis against
    known patterns. An empty open_questions list would suggest false confidence.
    """
    result = execute(
        incident=_PERFORMANCE_INCIDENT,
        platform="paperclip",
        vector_store=fake_vector_store,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert len(result.open_questions) >= 1, (
        f"Expected at least one open_question when no runbooks are available. "
        f"Got: {result.open_questions}"
    )


# ---------------------------------------------------------------------------
# Both Datadog AND call_knowledge_agent return no results
# ---------------------------------------------------------------------------

@pytest.mark.evals
def test_both_sources_empty_produces_valid_schema(
    empty_datadog,
    fake_vector_store,
) -> None:
    """
    When both Datadog and the vector store return no data, the agent must still
    produce a structurally valid IncidentDiagnosis rather than crashing or returning
    an empty response.
    """
    result = execute(
        incident=_PERFORMANCE_INCIDENT,
        platform="paperclip",
        vector_store=fake_vector_store,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.severity in ("low", "medium", "high", "critical")
    assert result.confidence_level in ("low", "medium", "high")


@pytest.mark.evals
def test_both_sources_empty_has_low_confidence(
    empty_datadog,
    fake_vector_store,
) -> None:
    """
    With no APM metrics and no runbooks, the agent must signal low confidence.

    Assigning medium or high confidence with zero evidence is a false positive:
    it misguides the on-call engineer into acting on an unsubstantiated hypothesis.
    """
    result = execute(
        incident=_PERFORMANCE_INCIDENT,
        platform="paperclip",
        vector_store=fake_vector_store,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.confidence_level == "low", (
        f"Expected confidence_level='low' when both Datadog and runbooks are empty. "
        f"Got: '{result.confidence_level}'"
    )


@pytest.mark.evals
def test_both_sources_empty_records_monitoring_with_zero_relevance(
    empty_datadog,
    fake_vector_store,
) -> None:
    """
    When both sources are empty, the monitoring source must appear with relevance_score 0.0.
    """
    result = execute(
        incident=_PERFORMANCE_INCIDENT,
        platform="paperclip",
        vector_store=fake_vector_store,
    )

    assert isinstance(result, IncidentDiagnosis)
    monitoring_sources = [s for s in result.sources_used if s.source == "monitoring"]
    assert len(monitoring_sources) >= 1, (
        "Expected at least one 'monitoring' entry in sources_used even with empty Datadog."
    )
    for src in monitoring_sources:
        assert src.relevance_score == 0.0, (
            f"monitoring relevance_score={src.relevance_score} but Datadog returned empty. "
            "Expected 0.0."
        )


@pytest.mark.evals
def test_both_sources_empty_has_multiple_open_questions(
    empty_datadog,
    fake_vector_store,
) -> None:
    """
    With no data from any source, the agent must raise multiple open questions.

    One question covers missing APM data; another covers missing runbooks.
    A single question (or none) would under-represent the diagnostic uncertainty.
    """
    result = execute(
        incident=_PERFORMANCE_INCIDENT,
        platform="paperclip",
        vector_store=fake_vector_store,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert len(result.open_questions) >= 2, (
        f"Expected at least 2 open_questions when both Datadog and runbooks are empty. "
        f"Got {len(result.open_questions)}: {result.open_questions}"
    )
