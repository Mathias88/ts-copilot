import os
from pathlib import Path
from langchain_openai import ChatOpenAI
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
        requests_per_second=0.1,  # 1 request every 10s
        check_every_n_seconds=0.1,  # Check every 100ms whether allowed to make a request
        max_bucket_size=10,  # Controls the maximum burst size.
    )

    return ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.5,
        openai_api_key=os.environ["OPENAI_API_KEY"],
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
    """Obtiene percentiles de latencia (p75, p90, p95, p99) para un endpoint específico."""
    return PERCENTILES_TOTAL_RESPONSE


@tool
def datadog_get_error_rate() -> str:
    """Obtiene la tasa de errores y distribución de status codes para un endpoint."""
    return ERROR_RATE_RESPONSE


@tool
def datadog_get_throughput() -> str:
    """Obtiene el volumen de requests por minuto para un servicio."""
    return THROUGHPUT_RESPONSE


@tool
def datadog_agent(incident: str) -> str:
    """Agente especializado en consultar métricas y logs de Datadog para diagnosticar incidentes."""
    subagent = create_agent(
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

    response = subagent.invoke(
        {"messages": [{"role": "user", "content": incident}]},
        config={"recursion_limit": 10},
    )

    return response["messages"][-1].content


def _createAgent(platform: str, vector_store: Chroma):
    return create_agent(
        model=_model(),
        tools=[
            _make_retrieve_context_tool(vector_store),
            datadog_agent,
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
