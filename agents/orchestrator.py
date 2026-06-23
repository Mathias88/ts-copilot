from pathlib import Path

from langchain.agents import create_agent
from langchain_chroma import Chroma
from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate

from agents.llm import model, system_content
from agents.registry import all_skill_ids, capability
from config.platforms import platformSettings
from schemas.incident import IncidentDiagnosis

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "incident_system.md"


def _build_system_message(platform: str) -> SystemMessage:
    template_text = _PROMPT_PATH.read_text(encoding="utf-8")
    prompt = ChatPromptTemplate.from_messages([("system", template_text)])
    rendered = prompt.format_messages(**platformSettings.config[platform])
    return SystemMessage(content=system_content(rendered[0].content))


def build_orchestrator(
    platform: str, vector_store: Chroma | None = None, incident: str = ""
):
    tools = []
    for skill_id in all_skill_ids():
        try:
            tool_factory = capability(skill_id)
            tools.append(tool_factory(vector_store=vector_store))
        except ValueError:
            continue
    return create_agent(
        model=model(),
        tools=tools,
        system_prompt=_build_system_message(platform),
        response_format=IncidentDiagnosis,
    )
