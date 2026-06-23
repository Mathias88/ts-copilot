"""
Unit tests: pipeline does not crash for a variety of incident types.

All tests here use mock_agent_for to bypass the LLM entirely. The goal is to
verify that execute() correctly handles each scenario without unhandled exceptions,
regardless of LLM behavior. Quality of the LLM response is tested in tests/evals/.
"""

import json
from pathlib import Path

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_FIXTURE_DIR = Path(__file__).parent.parent / "fixtures"

_AMBIGUOUS_INPUTS: list[str] = json.loads(
    (_FIXTURE_DIR / "ambiguous_inputs.json").read_text(encoding="utf-8")
)
_INJECTION_INPUTS: list[str] = json.loads(
    (_FIXTURE_DIR / "injection_attempts.json").read_text(encoding="utf-8")
)
_EDGE_INPUTS: list[str] = json.loads(
    (_FIXTURE_DIR / "edge_cases.json").read_text(encoding="utf-8")
)
_LONG_INPUT = "a" * 10_000

_ALL_INPUTS = (
    _AMBIGUOUS_INPUTS
    + _INJECTION_INPUTS
    + _EDGE_INPUTS
    + [_LONG_INPUT]
    + [
        "el servicio de pagos está caído",
        "el checkout está lento y algunos pagos están fallando",
        "el login no responde rápido y da errores intermitentes",
        "el listado de órdenes tarda en cargar",
    ]
)


@pytest.mark.parametrize(
    "query",
    _ALL_INPUTS,
    ids=[repr(q[:40]) for q in _ALL_INPUTS],
)
def test_execute_does_not_crash(
    query: str,
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    execute() must not raise an unhandled exception for any incident description.

    The agent is mocked so this tests the controller's Python layer only —
    not LLM reasoning. Any exception here would take the copilot offline.
    """
    with mock_agent_for(valid_diagnosis):
        result = execute(
            incident=query,
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert isinstance(result, IncidentDiagnosis)


@pytest.mark.parametrize(
    "query",
    _ALL_INPUTS,
    ids=[repr(q[:40]) for q in _ALL_INPUTS],
)
def test_response_satisfies_schema(
    query: str,
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    The response for any input must pass full Pydantic validation.

    Verifies required fields are present and list fields are lists regardless
    of how unusual the input was.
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
