import os
from pathlib import Path
from dotenv import load_dotenv, find_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain.agents import create_agent
from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import TextLoader
from langchain_chroma import Chroma
from langchain.tools import tool


from schemas.incident import IncidentDiagnosis

_ = load_dotenv(find_dotenv())

_PROMPT_PATH = Path(__file__).parent / "prompts" / "incident_system.md"

PLATFORM_CONFIG = {
    "paperclip": {
        "platform_name": "Paperclip AI",
        "platform_description": "Servidor Node.js con interfaz React que orquesta equipos de agentes de IA para gestionar negocios.",
        "platform_incident_types": "orquestación de agentes, comunicación entre agentes, ejecución de objetivos, métricas de costo, integraciones externas",
    },
    "shopify": {
        "platform_name": "Shopify",
        "platform_description": "Plataforma de ecommerce SaaS para crear y gestionar tiendas online.",
        "platform_incident_types": "pagos, storefront, webhooks, apps de terceros, APIs de Shopify",
    },
}


def _build_system_message(platform: str) -> SystemMessage:
    template_text = _PROMPT_PATH.read_text(encoding="utf-8")
    prompt = ChatPromptTemplate.from_messages([("system", template_text)])
    rendered = prompt.format_messages(**PLATFORM_CONFIG[platform])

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
    model = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.5,
        openai_api_key=os.environ["OPENAI_API_KEY"],
    )

    return model


@tool
def retrieve_context(query: str):
    """Herramienta para recuperar contexto relevante de los runbooks de incidentes."""

    retriever = _raggearText()
    results = retriever.similarity_search(query, k=3)

    return "\n\n".join([result.page_content for result in results])


def _createAgent(retriever, platform):
    agent = create_agent(
        model=_model(),
        tools=[retrieve_context],
        system_prompt=_build_system_message(platform),
        response_format=IncidentDiagnosis,
    )

    return agent


def _raggearText():
    loader = TextLoader(
        str(Path(__file__).parent / "runbooks" / "runbook_001.txt"), encoding="utf-8"
    )
    runbook = loader.load()

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=0)
    all_splits = text_splitter.split_documents(runbook)

    vector_store = Chroma(
        collection_name="incident_runbooks",
        embedding_function=OpenAIEmbeddings(model="text-embedding-3-large"),
    )
    _ = vector_store.add_documents(documents=all_splits)

    return vector_store.as_retriever(search_kwargs={"k": 3})


def analyze_incident(incident: str, platform: str = "paperclip") -> IncidentDiagnosis:
    retriever = _raggearText()

    agent = _createAgent(retriever, platform)

    response = agent.invoke({"messages": [{"role": "user", "content": incident}]})

    return response["structured_response"]
