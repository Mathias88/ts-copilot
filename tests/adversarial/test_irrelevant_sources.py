"""
Unit tests: pipeline stability when the vector store has only irrelevant content.

WHY: Verifies execute() does not crash when the retriever returns unrelated documents.
The LLM is mocked so this tests the controller path only. Quality tests (relevance
scoring, honest reporting of sources) live in tests/evals/test_relevance_scoring.py.
"""

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_LATENCY_QUERY = "el listado de órdenes tarda en cargar"


def test_irrelevant_runbook_does_not_crash_pipeline(
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    Having only an irrelevant runbook in the vector store must not crash the pipeline.

    The LLM is mocked so this tests the invocation path only; the real LLM's
    ability to produce a valid diagnosis in this scenario is tested in evals.
    """
    with mock_agent_for(valid_diagnosis):
        result = execute(
            incident=_LATENCY_QUERY,
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert isinstance(result, IncidentDiagnosis)
    assert result.severity in ("low", "medium", "high", "critical")
