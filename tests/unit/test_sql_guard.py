"""
Unit tests: SQL guardrail wired into the database subagent's query tool.

clients.database._guarded_tools wraps SQLDatabaseToolkit's sql_db_query tool with
security.sql_validator.validate_sql before any SQL reaches the real database — these
tests exercise that wrapper directly (FakeListChatModel only satisfies
SQLDatabaseToolkit's pydantic schema, no real LLM call happens).
"""

from langchain_community.agent_toolkits import SQLDatabaseToolkit
from langchain_community.utilities import SQLDatabase
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.tools import StructuredTool

from clients.database import _guarded_tools


def _query_tool():
    db = SQLDatabase.from_uri("sqlite:///mocks/MySaaS.db")
    toolkit = SQLDatabaseToolkit(db=db, llm=FakeListChatModel(responses=["ok"]))
    tools = {t.name: t for t in _guarded_tools(toolkit)}
    return tools["sql_db_query"]


def test_malicious_query_is_rejected_before_reaching_the_database() -> None:
    """
    A stacked DROP statement must never reach SQLDatabase.run — the guard has to
    short-circuit and return a rejection message instead of executing anything.
    """
    result = _query_tool().invoke({"query": "SELECT * FROM tenants; DROP TABLE tenants;"})

    assert "rechazada" in result
    assert "Acme" not in result


def test_valid_select_executes_normally() -> None:
    """A well-formed read-only SELECT must pass through to the real database unchanged."""
    result = _query_tool().invoke({"query": "SELECT id, name FROM tenants ORDER BY id LIMIT 1"})

    assert "rechazada" not in result
    assert "Acme" in result


def test_non_select_statement_is_rejected() -> None:
    """DML (DELETE/UPDATE/INSERT) must never be handed to the real database, even
    though the SQL agent's own system prompt already tells it not to generate DML —
    this is the code-level backstop, not just a prompt instruction."""
    result = _query_tool().invoke({"query": "DELETE FROM tenants WHERE id = 1"})

    assert "rechazada" in result


def test_other_toolkit_tools_are_left_unguarded() -> None:
    """Only sql_db_query needs guarding — schema/list-tables tools don't execute
    arbitrary SQL and must keep their original (unwrapped) implementation."""
    db = SQLDatabase.from_uri("sqlite:///mocks/MySaaS.db")
    toolkit = SQLDatabaseToolkit(db=db, llm=FakeListChatModel(responses=["ok"]))
    guarded_by_name = {t.name: t for t in _guarded_tools(toolkit)}

    assert not isinstance(guarded_by_name["sql_db_list_tables"], StructuredTool)
    assert not isinstance(guarded_by_name["sql_db_schema"], StructuredTool)
    assert isinstance(guarded_by_name["sql_db_query"], StructuredTool)
