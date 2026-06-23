from pathlib import Path

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_chroma import Chroma
from langchain_core.messages import SystemMessage
from langchain_core.tools import create_retriever_tool

from agents.llm import model, system_content
from agents.registry import AgentCard, Skill, active, expose, register
from config.chroma import get_vector_store

_SKILL = "knowledge-base"
_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "knowledge_agent_system.md"


def _make_search_tool(vector_store: Chroma):
    return create_retriever_tool(
        vector_store.as_retriever(
            search_type="similarity_score_threshold",
            search_kwargs={"k": 3, "score_threshold": 0.5},
        ),
        "search_knowledge_base",
        "Herramienta para recuperar contexto relevante de los runbooks de incidentes.",
    )


def _system_prompt() -> SystemMessage:
    return SystemMessage(
        content=system_content(_PROMPT_PATH.read_text(encoding="utf-8"))
    )


def _build_subagent(vector_store: Chroma | None = None):
    vector_store = vector_store or get_vector_store()
    return create_agent(
        model=model(),
        tools=[_make_search_tool(vector_store)],
        system_prompt=_system_prompt(),
    )


_KNOWLEDGE_SKILL = Skill(
    id=_SKILL,
    name="Knowledge Base",
    description=(
        "Recupera contexto relevante de los runbooks de incidentes: busca en runbooks, "
        "documentacion interna y antecedentes de incidentes similares para diagnosticar "
        "el problema reportado."
    ),
    tags=[
        "runbook",
        "documentacion",
        "antecedentes",
        "historial",
        "workaround",
        "guia",
        "procedimiento",
        "knowledge base",
        "incidente similar",
        "conocimiento",
        "base de conocimiento",
        "incidente",
        "problema",
        "falla",
        "error",
        "bug",
        "lento",
        "datos",
        "rendimiento",
        "disponibilidad",
        "degradado",
        "inconsistencia",
        "caido",
    ],
    examples=[
        "busca si hay un runbook para problemas de pagos con Stripe",
        "que dice la documentacion sobre timeout de conexiones",
        "hubo un incidente similar la semana pasada",
        "workaround conocido para error de autenticacion",
    ],
)

register(
    AgentCard(
        name="rag",
        description="Subagente que recupera contexto relevante de runbooks via RAG sobre ChromaDB.",
        version="0.0.1",
        skills=[_KNOWLEDGE_SKILL],
        build=_build_subagent,
    )
)


def make_call_knowledge_agent_tool(vector_store: Chroma | None = None):
    @tool(
        "call_knowledge_agent",
        description=_KNOWLEDGE_SKILL.description,
    )
    def call_knowledge_agent(query: str) -> str:
        """Agente especializado en consultar la base de conocimiento interna (runbooks, postmortems, documentacion) de la empresa."""
        try:
            subagent = active(_SKILL).build(vector_store)
            response = subagent.invoke(
                {"messages": [{"role": "user", "content": query}]},
                config={"recursion_limit": 10},
            )
            messages = response.get("messages", [])
            if not messages:
                return "El agente de conocimiento no produjo respuesta."
            return messages[-1].content
        except ValueError:
            raise
        except Exception as e:
            return f"Error al consultar la base de conocimiento: {e}"

    return call_knowledge_agent


expose(_SKILL, lambda vector_store=None: make_call_knowledge_agent_tool(vector_store))
