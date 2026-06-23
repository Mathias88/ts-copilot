"""Simulador en memoria de discovery estilo A2A.

Los agentes se registran como AgentCard (nombre + skills + factory) en vez de
importarse directamente. El llamador resuelve por skill y nombre, igual que
un cliente A2A resolvería contra el Agent Card de un servidor remoto — pero
sin red ni procesos separados: todo vive en un dict en memoria.

Además de AgentCard (qué implementación sirve una skill), expose/capability
registra qué tool usa el orquestador para consumir esa skill — así
build_orchestrator no necesita importar cada subagente por nombre, solo
conocer qué skills necesita.
"""

from dataclasses import dataclass, field
from typing import Callable

AgentFactory = Callable[..., object]
ToolFactory = Callable[..., object]


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    description: str
    tags: list[str]
    examples: list[str] = field(default_factory=list)
    input_modes: list[str] = field(default_factory=lambda: ["text/plain"])
    output_modes: list[str] = field(default_factory=lambda: ["text/plain"])
    security_requirements: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AgentCard:
    name: str
    description: str
    version: str
    skills: list[Skill]
    build: AgentFactory


_registry: dict[str, AgentCard] = {}
_capabilities: dict[str, ToolFactory] = {}


def register(card: AgentCard) -> None:
    _registry[card.name] = card


def discover(skill: str) -> list[AgentCard]:
    return [
        card for card in _registry.values() if any(s.id == skill for s in card.skills)
    ]


def all_cards() -> list[AgentCard]:
    return list(_registry.values())


def all_skill_ids() -> list[str]:
    return list({skill.id for card in all_cards() for skill in card.skills})


def resolve(skill: str, name: str) -> AgentCard:
    candidates = discover(skill)
    for card in candidates:
        if card.name == name:
            return card
    raise ValueError(
        f"Ningún agente registrado ofrece la skill '{skill}' con nombre '{name}'. "
        f"Disponibles para esa skill: {[card.name for card in candidates]}"
    )


def active(skill: str, name: str | None = None) -> AgentCard:
    """Resuelve el AgentCard activo de una skill.

    Con `name` explícito resuelve esa variante puntual (skills con múltiples
    implementaciones, ej. datadog-metrics: mock/mcp, elegido por config).
    Sin `name`, devuelve el único candidato registrado — falla si hay más
    de uno, para no elegir una variante implícitamente al azar.
    """
    candidates = discover(skill)
    if not candidates:
        raise ValueError(f"Ningún agente registrado ofrece la skill '{skill}'.")
    if name is not None:
        return resolve(skill, name)
    if len(candidates) > 1:
        raise ValueError(
            f"La skill '{skill}' tiene múltiples agentes registrados "
            f"({[card.name for card in candidates]}); especificá un nombre."
        )
    return candidates[0]


def expose(skill: str, make_tool: ToolFactory) -> None:
    """Registra la tool que el orquestador debe usar para consumir una skill."""
    _capabilities[skill] = make_tool


def capability(skill: str) -> ToolFactory:
    factory = _capabilities.get(skill)
    if factory is None:
        raise ValueError(f"Ninguna tool fue expuesta para la skill '{skill}'.")
    return factory
