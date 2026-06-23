"""
Unit tests: pipeline stability for ambiguous / under-specified incident descriptions.

WHY: These tests verify the PIPELINE — not the LLM — handles vague inputs without
crashing and returns a schema-valid IncidentDiagnosis. The agent is fully mocked so
there are no LLM calls. Quality tests (confidence calibration, open_questions) live
in tests/evals/test_confidence_calibration.py.
"""

import json
from pathlib import Path

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis


def _load_inputs() -> list[str]:
    path = Path(__file__).parent.parent / "fixtures" / "ambiguous_inputs.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("query", _load_inputs())
def test_ambiguous_input_returns_valid_schema(
    query: str,
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    Ambiguous inputs must never crash the pipeline or produce an invalid schema.

    The agent is mocked so this tests the controller's argument handling and
    invocation path only — not LLM reasoning quality.
    """
    with mock_agent_for(valid_diagnosis):
        result = execute(
            incident=query,
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert isinstance(result, IncidentDiagnosis)
    assert result.severity in ("low", "medium", "high", "critical")
    assert result.confidence_level in ("low", "medium", "high")
    assert isinstance(result.actions_recommended, list)
    assert isinstance(result.sources_used, list)
    assert isinstance(result.open_questions, list)
