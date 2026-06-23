"""
Unit tests: input validation at the controller level.

These tests exercise the validation layer (schema + controller guards) without
invoking the LLM. No mocking needed for the basic guard tests since the errors
are raised before the agent is created.
"""

import pytest

from controllers.analyze_incident_controller import execute


def test_invalid_platform_raises_value_error(fake_vector_store) -> None:
    """
    An unrecognized platform name must raise ValueError before reaching the LLM.

    The router converts this to a 422 response. The exception must be raised
    synchronously so the on-call engineer immediately knows the request is malformed.
    """
    with pytest.raises(ValueError, match="no soportada"):
        execute(
            incident="el checkout está caído",
            platform="plataforma_inexistente",
            vector_store=fake_vector_store,
        )


def test_valid_platform_does_not_raise(
    fake_vector_store,
    mock_agent_for,
    valid_diagnosis,
) -> None:
    """
    A known platform name must not raise a ValueError from the platform guard.
    """
    with mock_agent_for(valid_diagnosis):
        result = execute(
            incident="el checkout está caído",
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert result is not None


def test_agent_none_response_raises_value_error(
    fake_vector_store,
    mock_agent_for,
) -> None:
    """
    If the agent returns structured_response=None, execute() must raise ValueError.

    This guard prevents the controller from returning None to the router, which
    would cause a serialization error or a 500 response instead of a meaningful
    error message.
    """
    from unittest.mock import MagicMock, patch

    mock_agent = MagicMock()
    mock_agent.invoke.return_value = {"structured_response": None}

    with patch(
        "controllers.analyze_incident_controller.build_orchestrator",
        return_value=mock_agent,
    ):
        with pytest.raises(ValueError, match="respuesta estructurada"):
            execute(
                incident="el checkout está caído",
                platform="paperclip",
                vector_store=fake_vector_store,
            )
