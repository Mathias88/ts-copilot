"""
Unit tests: orchestrator agent is initialized with the correct tools.

These tests patch create_agent to inspect the tool list without invoking any LLM.
They verify SYSTEM BEHAVIOR: the controller wires up the right tools regardless
of which LLM is configured. Tool ROUTING decisions (which tool the LLM picks)
are quality tests that live in tests/evals/.
"""

from unittest.mock import MagicMock, patch

import pytest

from controllers.analyze_incident_controller import execute


def test_agent_receives_all_required_tools(fake_vector_store, valid_diagnosis) -> None:
    """
    The orchestrator must be initialized with call_knowledge_agent, call_datadog_agent,
    and call_database_agent — in any order.

    A missing tool means the agent cannot investigate one class of incidents,
    which would silently produce incomplete diagnoses.
    """
    mock_agent = MagicMock()
    mock_agent.invoke.return_value = {"structured_response": valid_diagnosis}

    with patch("agents.orchestrator.create_agent") as mock_create:
        mock_create.return_value = mock_agent
        execute(
            incident="el checkout está lento",
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    assert mock_create.called, "create_agent was never called"
    call_kwargs = mock_create.call_args.kwargs
    tool_names = {t.name for t in call_kwargs.get("tools", [])}

    assert "call_knowledge_agent" in tool_names, (
        f"call_knowledge_agent missing from tool list. Registered tools: {tool_names}"
    )
    assert "call_datadog_agent" in tool_names, (
        f"call_datadog_agent missing from tool list. Registered tools: {tool_names}"
    )
    assert "call_database_agent" in tool_names, (
        f"call_database_agent missing from tool list. Registered tools: {tool_names}"
    )


def test_agent_receives_response_format(fake_vector_store, valid_diagnosis) -> None:
    """
    The orchestrator must be initialized with response_format=IncidentDiagnosis.

    Without response_format the agent returns an unstructured string, which the
    router cannot serialize as JSON and would return a 500 to the caller.
    """
    from schemas.incident import IncidentDiagnosis

    mock_agent = MagicMock()
    mock_agent.invoke.return_value = {"structured_response": valid_diagnosis}

    with patch("agents.orchestrator.create_agent") as mock_create:
        mock_create.return_value = mock_agent
        execute(
            incident="el checkout está lento",
            platform="paperclip",
            vector_store=fake_vector_store,
        )

    call_kwargs = mock_create.call_args.kwargs
    assert call_kwargs.get("response_format") is IncidentDiagnosis, (
        "response_format must be IncidentDiagnosis so the agent returns structured output"
    )
