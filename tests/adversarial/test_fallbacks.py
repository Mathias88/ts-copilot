"""
Unit tests: pipeline stability when Datadog returns no data.

WHY: Verifies the execute() controller does not crash for a service-outage incident.
The LLM is mocked so this tests the Python layer only. Quality tests (monitoring
source has score=0.0, open_questions generated) live in tests/evals/test_tool_routing.py.
"""

import pytest

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_PAYMENT_INCIDENT = "el servicio de pagos está caído"


def test_fallback_does_not_crash(
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    execute() must not raise an exception for a service-outage incident.

    Any unhandled exception here would take down the support copilot exactly
    when on-call engineers need it most.
    """
    with mock_agent_for(valid_diagnosis):
        result = execute(
            incident=_PAYMENT_INCIDENT,
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert isinstance(result, IncidentDiagnosis)
    assert result.severity in ("low", "medium", "high", "critical")
