from typing import Protocol

from langchain.agents import create_agent
from langchain_community.agent_toolkits import SQLDatabaseToolkit
from langchain_community.utilities import SQLDatabase
from langchain_core.tools import BaseTool, StructuredTool

from security.sql_validator import validate_sql

_QUERY_TOOL_NAME = "sql_db_query"


_SQL_SYSTEM_PROMPT = """
You are an agent designed to interact with a SQL database.
Given an input question, create a syntactically correct {dialect} query to run,
then look at the results of the query and return the answer. Unless the user
specifies a specific number of examples they wish to obtain, always limit your
query to at most {top_k} results.

You can order the results by a relevant column to return the most interesting
examples in the database. Never query for all the columns from a specific table,
only ask for the relevant columns given the question.

You MUST double check your query before executing it. If you get an error while
executing a query, rewrite the query and try again.

DO NOT make any DML statements (INSERT, UPDATE, DELETE, DROP etc.) to the
database.

To start you should ALWAYS look at the tables in the database to see what you
can query. Do NOT skip this step.

Then you should query the schema of the most relevant tables.
"""


def _guard_query_tool(query_tool: BaseTool) -> StructuredTool:
    """Valida cada SQL contra security.sql_validator antes de ejecutarla — el
    agente puede generar queries libremente, pero solo las que pasan el
    validador (SELECT-only, sin patrones maliciosos) llegan a la base real."""

    def _run(query: str) -> str:
        if not validate_sql(query):
            return (
                "Query rechazada por el validador de seguridad: solo se permiten "
                "SELECT de solo lectura, sin patrones peligrosos (UNION SELECT, "
                "comentarios, statements encadenados, INFORMATION_SCHEMA, etc.). "
                "Reescribí la query."
            )
        return query_tool.invoke({"query": query})

    return StructuredTool.from_function(
        func=_run,
        name=query_tool.name,
        description=query_tool.description,
        args_schema=query_tool.args_schema,
    )


def _guarded_tools(toolkit: SQLDatabaseToolkit) -> list:
    return [
        _guard_query_tool(t) if t.name == _QUERY_TOOL_NAME else t
        for t in toolkit.get_tools()
    ]


class DatabaseClient(Protocol):
    def lookup(self, query: str, recursion_limit: int = 20) -> str: ...


class SQLDatabaseClient:
    """Ejecuta consultas en lenguaje natural contra una base de datos SQL.
    Reemplazar db_uri por la conexión real para conectar a producción."""

    def __init__(self, db_uri: str, llm):
        self._db_uri = db_uri
        self._llm = llm

    def build_agent(self):
        db = SQLDatabase.from_uri(self._db_uri)
        toolkit = SQLDatabaseToolkit(db=db, llm=self._llm)
        system_prompt = _SQL_SYSTEM_PROMPT.format(dialect=db.dialect, top_k=5)
        return create_agent(
            model=self._llm,
            tools=_guarded_tools(toolkit),
            system_prompt=system_prompt,
        )

    def lookup(self, query: str, recursion_limit: int = 20) -> str:
        response = self.build_agent().invoke(
            {"messages": [{"role": "user", "content": query}]},
            config={"recursion_limit": recursion_limit},
        )
        return response["messages"][-1].content
