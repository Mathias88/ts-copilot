import os
from pathlib import Path
from langchain.agents import create_agent
from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain.tools import tool
from langchain_chroma import Chroma
from mocks.datadog_apm import (
    ERROR_RATE_RESPONSE,
    PERCENTILES_TOTAL_RESPONSE,
    THROUGHPUT_RESPONSE,
)
from schemas.incident import IncidentDiagnosis
from config.platforms import platformSettings
from langchain_core.tools import create_retriever_tool
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain.chat_models import init_chat_model
from langchain_community.utilities import SQLDatabase
from langchain_community.agent_toolkits import SQLDatabaseToolkit


_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "incident_system.md"
_DATADOG_PROMPT_PATH = (
    Path(__file__).parent.parent / "prompts" / "datadog_agent_system.md"
)


def _use_cache_control() -> bool:
    return os.getenv("MODEL_PROVIDER", "openai") == "anthropic"


def _system_content(text: str) -> list | str:
    if _use_cache_control():
        return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]
    return text


def _build_system_message(platform: str) -> SystemMessage:
    template_text = _PROMPT_PATH.read_text(encoding="utf-8")
    prompt = ChatPromptTemplate.from_messages([("system", template_text)])
    rendered = prompt.format_messages(**platformSettings.config[platform])
    return SystemMessage(content=_system_content(rendered[0].content))


def _model():
    return init_chat_model(
        model=os.getenv("MODEL_NAME", "gpt-4o-mini"),
        model_provider=os.getenv("MODEL_PROVIDER") or None,
        temperature=0.5,
        rate_limiter=_rate_limiter(),
    )


def _rate_limiter():
    return InMemoryRateLimiter(
        requests_per_second=0.1,
        check_every_n_seconds=0.1,
        max_bucket_size=10,
    )


def _make_retrieve_context_tool(vector_store: Chroma):
    return create_retriever_tool(
        vector_store.as_retriever(
            search_type="similarity_score_threshold",
            search_kwargs={"k": 3, "score_threshold": 0.5},
        ),
        "retrieve_context",
        "Herramienta para recuperar contexto relevante de los runbooks de incidentes.",
    )


@tool
def datadog_get_latency_percentiles() -> str:
    """Obtiene percentiles de latencia (p75, p90, p95, p99) para un endpoint especifico."""
    return PERCENTILES_TOTAL_RESPONSE


@tool
def datadog_get_error_rate() -> str:
    """Obtiene la tasa de errores y distribucion de status codes para un endpoint."""
    return ERROR_RATE_RESPONSE


@tool
def datadog_get_throughput() -> str:
    """Obtiene el volumen de requests por minuto para un servicio."""
    return THROUGHPUT_RESPONSE


def _build_datadog_subagent():
    return create_agent(
        model=_model(),
        tools=[
            datadog_get_latency_percentiles,
            datadog_get_error_rate,
            datadog_get_throughput,
            db_lookup,
        ],
        system_prompt=SystemMessage(
            content=_system_content(_DATADOG_PROMPT_PATH.read_text(encoding="utf-8"))
        ),
    )


@tool(
    "call_datadog_agent",
    description="Herramienta para consultar metricas y logs de Datadog a traves de un agente especializado.",
)
def call_datadog_agent(incident: str) -> str:
    """Agente especializado en consultar metricas y logs de Datadog para diagnosticar incidentes."""
    response = _build_datadog_subagent().invoke(
        {"messages": [{"role": "user", "content": incident}]},
        config={"recursion_limit": 20},
    )

    return response["messages"][-1].content


@tool(
    "call_database_agent",
    description=(
        "Busca evidencia de problemas en la capa de datos: queries lentas, índices faltantes "
        "o incorrectos, inconsistencias de datos, errores de integridad, volúmenes anómalos en tablas. "
        "NO invocar para resolver identificadores técnicos ni para incidentes ajenos a la base de datos "
        "(UI, red, auth sin acceso a datos, integraciones de terceros)."
    ),
)
def call_database_agent(incident: str) -> str:
    """Subagente especializado en buscar evidencia de problemas en la capa de datos."""
    response = _build_sql_interpreter_subagent().invoke(
        {"messages": [{"role": "user", "content": incident}]},
        config={"recursion_limit": 20},
    )
    return response["messages"][-1].content


def _build_sql_interpreter_subagent():
    db = SQLDatabase.from_uri("sqlite:///mocks/MySaaS.db")
    toolkit = SQLDatabaseToolkit(db=db, llm=_model())

    system_prompt = """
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
    """.format(
        dialect=db.dialect,
        top_k=5,
    )

    return create_agent(
        model=_model(),
        tools=toolkit.get_tools(),
        system_prompt=system_prompt,
    )


@tool(
    "db_lookup",
    description=(
        "Resuelve identificadores técnicos (tenant_id, order_id, product_id, etc.) "
        "a partir de términos de negocio como el nombre de una tienda, cliente o producto. "
        "Invocar antes de consultar métricas cuando el incidente menciona entidades por nombre "
        "en lugar de ID técnico."
    ),
)
def db_lookup(query: str) -> str:
    """Resuelve nombres de negocio a identificadores técnicos consultando la base de datos."""
    response = _build_sql_interpreter_subagent().invoke(
        {"messages": [{"role": "user", "content": query}]},
        config={"recursion_limit": 10},
    )
    return response["messages"][-1].content


def _createAgent(platform: str, vector_store: Chroma):
    return create_agent(
        model=_model(),
        tools=[
            _make_retrieve_context_tool(vector_store),
            call_datadog_agent,
            call_database_agent,
        ],
        system_prompt=_build_system_message(platform),
        response_format=IncidentDiagnosis,
    )


def execute(incident: str, platform: str, vector_store: Chroma) -> IncidentDiagnosis:

    # db = SQLDatabase.from_uri("sqlite:///mocks/MySaaS.db")

    # print(f"Dialect: {db.dialect}")
    # print(f"Available tables: {db.get_usable_table_names()}")

    # from langchain_community.agent_toolkits import SQLDatabaseToolkit

    # toolkit = SQLDatabaseToolkit(db=db, llm=_model())

    # tools = toolkit.get_tools()

    # for tool in tools:
    #     print(f"{tool.name}: {tool.description}\n")

    # return IncidentDiagnosis(  # DEBUG: early exit
    #     severity="low",
    #     confidence_level="low",
    #     actions_recommended=[],
    #     services_affected=[],
    #     sources_used=[],
    #     open_questions=[],
    # )

    if platform not in platformSettings.config:
        raise ValueError(
            f"Plataforma '{platform}' no soportada. Configuraciones disponibles: {list(platformSettings.config.keys())}"
        )

    agent = _createAgent(platform, vector_store)
    response = agent.invoke(
        {"messages": [{"role": "user", "content": incident}]},
        config={"recursion_limit": 20},
    )
    return response["structured_response"]
