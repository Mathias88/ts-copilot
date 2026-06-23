"""
Unit tests: pipeline stability for mixed-symptom incidents.

WHY: Verifies execute() does not crash when the incident combines latency and error
symptoms. The LLM is mocked so this tests the controller path only. Tool routing
quality (monitoring + runbook in sources_used) and response completeness are tested
in tests/evals/test_tool_routing.py.
"""

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_MIXED_INPUTS = [
    "el checkout está lento y algunos pagos están fallando",
    "el login no responde rápido y da errores intermitentes",
]


@pytest.mark.parametrize("query", _MIXED_INPUTS)
def test_mixed_symptoms_does_not_crash_pipeline(
    query: str,
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    Mixed latency+error inputs must not crash the controller pipeline.

    The agent is mocked so this tests the execute() invocation path only.
    """
    with mock_agent_for(valid_diagnosis):
        result = execute(
            incident=query,
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert isinstance(result, IncidentDiagnosis)
    assert result.severity in ("low", "medium", "high", "critical")
