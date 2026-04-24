import os
from pathlib import Path
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain.tools import tool
from langchain_chroma import Chroma
from mocks.datadog_apm import PERCENTILES_TOTAL_RESPONSE
from schemas.incident import IncidentDiagnosis
from config.platforms import platformSettings
from langchain_core.tools import create_retriever_tool

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "incident_system.md"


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
    return ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.5,
        openai_api_key=os.environ["OPENAI_API_KEY"],
    )


def _make_retrieve_context_tool(vector_store: Chroma):
    return create_retriever_tool(
        vector_store.as_retriever(search_kwargs={"k": 3}),
        "retrieve_context",
        "Herramienta para recuperar contexto relevante de los runbooks de incidentes.",
    )


@tool
def query_datadog(query: str) -> str:
    """Consulta métricas de rendimiento, latencia, disponibilidad y calidad de servicio desde Datadog APM."""
    return PERCENTILES_TOTAL_RESPONSE


def _createAgent(platform: str, vector_store: Chroma):
    return create_agent(
        model=_model(),
        tools=[_make_retrieve_context_tool(vector_store), query_datadog],
        system_prompt=_build_system_message(platform),
        response_format=IncidentDiagnosis,
    )


def analyze_incident(
    incident: str, platform: str, vector_store: Chroma
) -> IncidentDiagnosis:
    if platform not in platformSettings.config:
        raise ValueError(
            f"Plataforma '{platform}' no soportada. Configuraciones disponibles: {list(platformSettings.config.keys())}"
        )

    agent = _createAgent(platform, vector_store)
    response = agent.invoke(
        {"messages": [{"role": "user", "content": incident}]},
    )
    return response["structured_response"]
