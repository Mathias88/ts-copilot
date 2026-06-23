from agents.orchestrator import build_orchestrator
from config.platforms import platformSettings
from config.settings import settings
from schemas.incident import IncidentDiagnosis


def execute(
    incident: str,
    platform: str,
    vector_store,
    callbacks: list | None = None,
) -> IncidentDiagnosis:
    if platform not in platformSettings.config:
        raise ValueError(
            f"Plataforma '{platform}' no soportada. Configuraciones disponibles: {list(platformSettings.config.keys())}"
        )

    agent = build_orchestrator(platform, vector_store, incident=incident)
    config = {"recursion_limit": settings.max_recursion}
    if callbacks:
        config["callbacks"] = callbacks

    response = agent.invoke(
        {"messages": [{"role": "user", "content": incident}]},
        config=config,
    )

    structured = response.get("structured_response")
    if structured is None:
        raise ValueError(
            "El agente no produjo una respuesta estructurada válida. "
            "Posible causa: límite de recursión alcanzado o el modelo no pudo "
            "seguir el esquema de salida requerido."
        )
    return structured
