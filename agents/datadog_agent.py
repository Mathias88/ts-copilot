from pathlib import Path

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import SystemMessage

from agents.llm import model, system_content
from agents.registry import AgentCard, Skill, active, expose, register
from clients.database import DatabaseClient, SQLDatabaseClient
from clients.datadog import DatadogClient, MockDatadogClient
from clients.datadog_mcp import load_datadog_mcp_tools
from config.settings import settings

_SKILL = "datadog-metrics"
_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "datadog_agent_system.md"
_MCP_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "datadog_agent_mcp_system.md"


def _make_datadog_tools(client: DatadogClient) -> list:
    @tool
    def datadog_get_latency_percentiles(endpoint: str) -> dict:
        """Obtiene percentiles de latencia (p75, p90, p95, p99) para un endpoint específico."""
        return client.get_latency_percentiles(endpoint)

    @tool
    def datadog_get_error_rate(endpoint: str) -> dict:
        """Obtiene la tasa de errores y distribución de status codes para un endpoint."""
        return client.get_error_rate(endpoint)

    @tool
    def datadog_get_throughput(service: str) -> dict:
        """Obtiene el volumen de requests por minuto para un servicio."""
        return client.get_throughput(service)

    return [datadog_get_latency_percentiles, datadog_get_error_rate, datadog_get_throughput]


def _make_db_lookup_tool(client: DatabaseClient):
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
        return client.lookup(query, recursion_limit=10)

    return db_lookup


def _system_prompt() -> SystemMessage:
    return SystemMessage(content=system_content(_PROMPT_PATH.read_text(encoding="utf-8")))


def _mcp_system_prompt() -> SystemMessage:
    return SystemMessage(content=system_content(_MCP_PROMPT_PATH.read_text(encoding="utf-8")))


def _build_subagent_mock(db_client: DatabaseClient | None = None):
    db_client = db_client or SQLDatabaseClient(settings.database_url, model())
    return create_agent(
        model=model(),
        tools=[
            *_make_datadog_tools(MockDatadogClient()),
            _make_db_lookup_tool(db_client),
        ],
        system_prompt=_system_prompt(),
    )


def _build_subagent_mcp(db_client: DatabaseClient | None = None):
    db_client = db_client or SQLDatabaseClient(settings.database_url, model())
    return create_agent(
        model=model(),
        tools=[
            *load_datadog_mcp_tools(),
            _make_db_lookup_tool(db_client),
        ],
        system_prompt=_mcp_system_prompt(),
    )


_DATADOG_SKILL = Skill(
    id=_SKILL,
    name="Datadog APM Metrics",
    description=(
        "Subagente especializado en Datadog APM: analiza metricas de latencia, "
        "tasa de errores y throughput para diagnosticar problemas de rendimiento "
        "y disponibilidad a traves de un agente especializado."
    ),
    tags=[
        "rendimiento", "latencia", "lento", "timeout", "error",
        "caido", "disponibilidad", "p99", "throughput", "apm",
        "5xx", "degradado", "saturacion", "slow", "timeouts",
    ],
    examples=[
        "el checkout esta lento, tarda mas de 10 segundos",
        "el endpoint /orders devuelve error 500",
        "el servicio no responde, esta caido desde hace 5 minutos",
        "la latencia aumento repentinamente",
    ],
)

register(
    AgentCard(
        name="mock",
        description="Subagente de Datadog con cliente mock para metricas y logs.",
        version="0.0.1",
        skills=[_DATADOG_SKILL],
        build=_build_subagent_mock,
    )
)
register(
    AgentCard(
        name="mcp",
        description="Subagente de Datadog que consulta el servidor MCP real de Datadog (HTTP) para metricas y traces.",
        version="0.0.1",
        skills=[_DATADOG_SKILL],
        build=_build_subagent_mcp,
    )
)


@tool(
    "call_datadog_agent",
    description=_DATADOG_SKILL.description,
)
def call_datadog_agent(incident: str) -> str:
    """Agente especializado en consultar metricas y logs de Datadog para diagnosticar incidentes."""
    try:
        datadog_agent = active(_SKILL, settings.datadog_agent_variant).build()
        response = datadog_agent.invoke(
            {"messages": [{"role": "user", "content": incident}]},
            config={"recursion_limit": 20},
        )
        messages = response.get("messages", [])
        if not messages:
            return "El agente de Datadog no produjo respuesta."
        return messages[-1].content
    except ValueError:
        raise
    except Exception as e:
        return f"Error al consultar Datadog: {e}"


expose(_SKILL, lambda vector_store=None: call_datadog_agent)
