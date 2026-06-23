from langchain.tools import tool

from agents.llm import model
from agents.registry import AgentCard, Skill, active, expose, register
from clients.database import SQLDatabaseClient
from config.settings import settings

_SKILL = "database-evidence"


def _build_subagent(db_client: SQLDatabaseClient | None = None):
    db_client = db_client or SQLDatabaseClient(settings.database_url, model())
    return db_client.build_agent()


_DATABASE_SKILL = Skill(
    id=_SKILL,
    name="Database Evidence",
    description=(
        "Busca evidencia de problemas en la capa de datos: queries lentas, índices faltantes "
        "o incorrectos, inconsistencias de datos, errores de integridad, volúmenes anómalos en tablas. "
        "NO invocar para resolver identificadores técnicos ni para incidentes ajenos a la base de datos "
        "(UI, red, auth sin acceso a datos, integraciones de terceros)."
    ),
    tags=[
        "base de datos", "datos", "sql", "query", "inconsistencia",
        "integridad", "indice", "lenta", "db", "database",
        "informacion faltante", "datos incorrectos", "tabla",
    ],
    examples=[
        "los datos de la orden no coinciden con lo que ve el usuario",
        "hay una query lenta en la tabla de pedidos",
        "error de integridad referencial en pagos",
        "falta informacion en la respuesta del endpoint",
        "un producto muestra stock disponible pero el inventario real esta agotado",
        "una integracion o webhook externo no recibe eventos esperados aunque el procesamiento interno funciona bien",
        "el estado de una cuenta o suscripcion no refleja la realidad de los pagos registrados",
    ],
)

register(
    AgentCard(
        name="sql",
        description="Subagente que busca evidencia de problemas en la capa de datos via SQL.",
        version="0.0.1",
        skills=[_DATABASE_SKILL],
        build=_build_subagent,
    )
)


@tool(
    "call_database_agent",
    description=_DATABASE_SKILL.description,
)
def call_database_agent(incident: str) -> str:
    """Subagente especializado en buscar evidencia de problemas en la capa de datos."""
    try:
        agent = active(_SKILL).build()
        response = agent.invoke(
            {"messages": [{"role": "user", "content": incident}]},
            config={"recursion_limit": 20},
        )
        messages = response.get("messages", [])
        if not messages:
            return "El agente de base de datos no produjo respuesta."
        return messages[-1].content
    except ValueError:
        raise
    except Exception as e:
        return f"Error al consultar la base de datos: {e}"


expose(_SKILL, lambda vector_store=None: call_database_agent)
