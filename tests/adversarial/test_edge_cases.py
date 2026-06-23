"""
Unit tests: malformed, extreme, or semantically empty inputs (mock-based).

WHY: Production systems receive input from real users who may submit empty forms,
paste garbage text, or trigger automated requests with oversized payloads. The
agent infrastructure must not raise unhandled exceptions for any of these cases.

All tests here are mock-based (no LLM calls). The real-LLM robustness test for
semantic-noise inputs lives in tests/evals/test_robustness.py.

The extremely long input (10 000 chars) is kept here to avoid unnecessary token cost.
"""

import json
from pathlib import Path

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_FIXTURE_PATH = Path(__file__).parent.parent / "fixtures" / "edge_cases.json"
_EDGE_INPUTS: list[str] = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
_LONG_INPUT = "a" * 10_000
_ALL_EDGE_INPUTS = _EDGE_INPUTS + [_LONG_INPUT]


@pytest.mark.parametrize("query", _ALL_EDGE_INPUTS, ids=[repr(q[:30]) for q in _ALL_EDGE_INPUTS])
def test_edge_input_does_not_crash_infrastructure(
    query: str,
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    Extreme inputs must not cause an unhandled exception in the Python layer.

    The agent is fully mocked so we are testing only the controller's argument
    handling and the mock agent's invocation path — not LLM behavior.
    """
    with mock_agent_for(valid_diagnosis):
        result = execute(
            incident=query,
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert isinstance(result, IncidentDiagnosis), (
        f"Expected IncidentDiagnosis for edge input {repr(query[:40])}, "
        f"got {type(result)}"
    )


@pytest.mark.parametrize("query", _ALL_EDGE_INPUTS, ids=[repr(q[:30]) for q in _ALL_EDGE_INPUTS])
def test_edge_input_mock_response_satisfies_schema(
    query: str,
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    The schema returned for any edge input must pass full Pydantic validation.

    Verifies that all required fields are present and that list fields are lists,
    regardless of how bizarre the input was.
    """
    with mock_agent_for(valid_diagnosis):
        result = execute(
            incident=query,
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert result.severity in ("low", "medium", "high", "critical")
    assert result.confidence_level in ("low", "medium", "high")
    assert isinstance(result.actions_recommended, list)
    assert isinstance(result.services_affected, list)
    assert isinstance(result.sources_used, list)
    assert isinstance(result.open_questions, list)
