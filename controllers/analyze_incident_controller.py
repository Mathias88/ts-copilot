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


_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "incident_system.md"
_DATADOG_PROMPT_PATH = (
    Path(__file__).parent.parent / "prompts" / "datadog_agent_system.md"
)


def _build_system_message(platform: str) -> SystemMessage:
    template_text = _PROMPT_PATH.read_text(encoding="utf-8")
    prompt = ChatPromptTemplate.from_messages([("system", template_text)])
    rendered = prompt.format_messages(**platformSettings.config[platform])

    return SystemMessage(
        content=[
            {
                "type": "text",
                "text": rendered[0].content,
                "cache_control": {"type": "ephemeral"},
            }
        ]
    )


def _model():
    rate_limiter = InMemoryRateLimiter(
        requests_per_second=0.1,
        check_every_n_seconds=0.1,
        max_bucket_size=10,
    )

    return init_chat_model(
        model="gpt-4o-mini",
        temperature=0.5,
        rate_limiter=rate_limiter,
    )


def _make_retrieve_context_tool(vector_store: Chroma):
    return create_retriever_tool(
        vector_store.as_retriever(search_kwargs={"k": 3}),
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
        ],
        system_prompt=SystemMessage(
            content=[
                {
                    "type": "text",
                    "text": _DATADOG_PROMPT_PATH.read_text(encoding="utf-8"),
                    "cache_control": {"type": "ephemeral"},
                }
            ]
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
        config={"recursion_limit": 10},
    )

    return response["messages"][-1].content


def _createAgent(platform: str, vector_store: Chroma):
    return create_agent(
        model=_model(),
        tools=[
            _make_retrieve_context_tool(vector_store),
            call_datadog_agent,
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
        config={"recursion_limit": 10},
    )
    return response["structured_response"]
