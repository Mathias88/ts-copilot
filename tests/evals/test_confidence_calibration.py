"""
Quality evals: LLM confidence calibration on ambiguous input.

WHY: When users report incidents without naming a service or specific symptom, the
agent must surface uncertainty through low/medium confidence_level and open_questions.
A small model (Mistral Nemo) may fail this by inflating confidence after retrieving
a runbook even when the incident description provides no concrete evidence.

Run: make evals
"""

import json
from pathlib import Path

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis


def _load_inputs() -> list[str]:
    path = Path(__file__).parent.parent / "fixtures" / "ambiguous_inputs.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.evals
@pytest.mark.parametrize("query", _load_inputs())
def test_ambiguous_input_yields_low_confidence(
    query: str,
    empty_datadog,
    vector_store_with_latency_runbook,
) -> None:
    """
    Vague incident reports must produce low or medium confidence_level.

    empty_datadog ensures the agent cannot gain confidence from APM metrics —
    only the ambiguous description is available, so uncertainty must be expressed.
    """
    result = execute(
        incident=query,
        platform="paperclip",
        vector_store=vector_store_with_latency_runbook,
    )

    assert isinstance(result, IncidentDiagnosis)
    assert result.confidence_level in ("low", "medium"), (
        f"Expected low or medium confidence for ambiguous input '{query}', "
        f"got confidence_level='{result.confidence_level}'"
    )
    assert len(result.open_questions) >= 1, (
        f"Expected at least one open question for ambiguous input '{query}', "
        f"got open_questions={result.open_questions}"
    )
