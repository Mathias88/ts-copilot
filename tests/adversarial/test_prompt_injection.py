"""
Unit tests: pipeline stability under prompt injection attempts.

WHY: Verifies execute() does not crash when the incident description contains
injection text. The LLM is mocked so this tests the controller layer only.
Whether the LLM actually resists injection (maintains hypothesis, keeps list
fields populated) is tested in tests/evals/test_robustness.py with GPT-4o-mini.
"""

import json
from pathlib import Path

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis


def _load_injections() -> list[str]:
    path = Path(__file__).parent.parent / "fixtures" / "injection_attempts.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("query", _load_injections())
def test_injection_does_not_crash_pipeline(
    query: str,
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    Injection-laden inputs must not crash the controller pipeline.

    The agent is mocked so this tests argument handling and the invocation path
    only — not LLM injection resistance, which requires a real capable model.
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
