from pathlib import Path
from langchain.agents import create_agent
from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain.tools import tool
from langchain_chroma import Chroma
from schemas.incident import IncidentDiagnosis
from config.platforms import platformSettings
from langchain_core.tools import create_retriever_tool
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain.chat_models import init_chat_model
import clients.datadog as datadog_module
from clients.datadog import DatadogClient
from clients.database import DatabaseClient, SQLDatabaseClient
from config.settings import settings


_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "incident_system.md"
_DATADOG_PROMPT_PATH = (
    Path(__file__).parent.parent / "prompts" / "datadog_agent_system.md"
)


def _use_cache_control() -> bool:
    return (settings.model_provider or "openai") == "anthropic"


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
        model=settings.model_name,
        model_provider=settings.model_provider,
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


def _resolve_datadog_client() -> DatadogClient:
    return datadog_module.resolve(settings.datadog_client_class)


def _build_datadog_subagent(
    datadog_client: DatadogClient | None = None,
    db_client: DatabaseClient | None = None,
):
    if datadog_client is None:
        datadog_client = _resolve_datadog_client()
    db_client = db_client or SQLDatabaseClient(settings.database_url, _model())
    return create_agent(
        model=_model(),
        tools=[
            *_make_datadog_tools(datadog_client),
            _make_db_lookup_tool(db_client),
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
    try:
        response = _build_datadog_subagent().invoke(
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
    try:
        client = SQLDatabaseClient(settings.database_url, _model())
        messages_raw = client.lookup(incident, recursion_limit=20)
        if not messages_raw:
            return "El agente de base de datos no produjo respuesta."
        return messages_raw
    except Exception as e:
        return f"Error al consultar la base de datos: {e}"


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
    if platform not in platformSettings.config:
        raise ValueError(
            f"Plataforma '{platform}' no soportada. Configuraciones disponibles: {list(platformSettings.config.keys())}"
        )

    agent = _createAgent(platform, vector_store)
    response = agent.invoke(
        {"messages": [{"role": "user", "content": incident}]},
        config={"recursion_limit": 25},
    )
    structured = response.get("structured_response")
    if structured is None:
        raise ValueError(
            "El agente no produjo una respuesta estructurada válida. "
            "Posible causa: límite de recursión alcanzado o el modelo no pudo "
            "seguir el esquema de salida requerido."
        )
    return structured
