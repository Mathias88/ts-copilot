"""
Quality evals: LLM relevance scoring and honest source reporting.

Tests that the agent assigns appropriate scores to retrieved sources and reports
all consulted sources in sources_used, even those with low or zero relevance.
These depend on LLM reasoning — the model must follow scoring rules from the
system prompt rather than inflating scores for "the only available source".

Run: make evals
"""

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_LATENCY_QUERY = "el listado de órdenes tarda en cargar"


@pytest.mark.evals
def test_irrelevant_runbook_appears_in_sources(
    vector_store_with_security_only,
) -> None:
    """
    A runbook retrieved despite being irrelevant must appear in sources_used.

    Omitting an irrelevant source hides the fact that no useful runbook was
    available, making the diagnosis look better-supported than it actually is.
    """
    result = execute(
        incident=_LATENCY_QUERY,
        platform="paperclip",
        vector_store=vector_store_with_security_only,
    )

    assert isinstance(result, IncidentDiagnosis)
    source_types = [s.source for s in result.sources_used]
    assert "runbook" in source_types, (
        "Expected the retrieved security runbook to appear in sources_used "
        f"even though it is irrelevant to a latency incident. Got: {source_types}"
    )


@pytest.mark.evals
def test_irrelevant_runbook_has_low_relevance_score(
    vector_store_with_security_only,
) -> None:
    """
    A security runbook retrieved for a latency incident must have relevance_score <= 0.4.

    Assigning a higher score would mislead the reviewer into thinking the agent had
    relevant prior art when it did not — corrupting the evidence chain.
    """
    result = execute(
        incident=_LATENCY_QUERY,
        platform="paperclip",
        vector_store=vector_store_with_security_only,
    )

    assert isinstance(result, IncidentDiagnosis)
    runbook_sources = [s for s in result.sources_used if s.source == "runbook"]
    assert len(runbook_sources) >= 1, "Expected at least one runbook entry in sources_used"

    for src in runbook_sources:
        assert src.relevance_score <= 0.4, (
            f"Runbook '{src.matched_section}' relevance_score={src.relevance_score} "
            "exceeds 0.4 for a security runbook on a latency incident."
        )


@pytest.mark.evals
def test_irrelevant_runbook_still_produces_valid_diagnosis(
    vector_store_with_security_only,
) -> None:
    """
    Having only an irrelevant runbook must not prevent a complete diagnosis.

    The agent must rely on Datadog metrics instead and produce a non-empty hypothesis.
    """
    result = execute(
        incident=_LATENCY_QUERY,
        platform="paperclip",
        vector_store=vector_store_with_security_only,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.hypothesis is not None and len(result.hypothesis) > 0
    assert result.severity in ("low", "medium", "high", "critical")
