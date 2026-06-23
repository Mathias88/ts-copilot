import asyncio
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from langchain_core.tools import BaseTool, StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient

from config.settings import settings


def _build_endpoint_url() -> str:
    if not settings.dd_mcp_server_url:
        raise ValueError(
            "DD_MCP_SERVER_URL no está configurada. Copiá el endpoint MCP de tu "
            "organización Datadog (varía por sitio: US1, US3, US5, EU, etc.) desde "
            "https://docs.datadoghq.com/mcp_server/setup/ con tu cuenta logueada."
        )
    parsed = urlparse(settings.dd_mcp_server_url)
    query = dict(parse_qsl(parsed.query))
    query.setdefault("toolsets", settings.dd_mcp_toolsets)
    return urlunparse(parsed._replace(query=urlencode(query)))


def _to_sync_tool(mcp_tool: BaseTool) -> StructuredTool:
    """langchain-mcp-adapters solo expone coroutine; el resto del proyecto invoca
    agentes con .invoke() sync, así que cada tool necesita un wrapper sync propio."""

    def _run(**kwargs):
        return asyncio.run(mcp_tool.coroutine(**kwargs))

    return StructuredTool.from_function(
        func=_run,
        name=mcp_tool.name,
        description=mcp_tool.description,
        args_schema=mcp_tool.args_schema,
    )


async def _aload_datadog_mcp_tools() -> list:
    if not settings.dd_api_key or not settings.dd_application_key:
        raise ValueError(
            "DD_API_KEY y DD_APPLICATION_KEY son obligatorias para conectar al "
            "servidor MCP real de Datadog."
        )
    client = MultiServerMCPClient(
        {
            "datadog": {
                "transport": "streamable_http",
                "url": _build_endpoint_url(),
                "headers": {
                    "DD_API_KEY": settings.dd_api_key,
                    "DD_APPLICATION_KEY": settings.dd_application_key,
                },
            }
        }
    )
    return await client.get_tools()


def load_datadog_mcp_tools() -> list[StructuredTool]:
    """Conecta al servidor MCP real de Datadog (HTTP, toolsets de solo lectura) y
    devuelve sus tools como BaseTool sync de LangChain."""
    mcp_tools = asyncio.run(_aload_datadog_mcp_tools())
    return [_to_sync_tool(t) for t in mcp_tools]
