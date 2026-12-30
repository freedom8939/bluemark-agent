from bluemark_agent.permissions.mcp import allowed_in_ask, requires_approval

from .registry import discover_tools
from .servers import SERVERS


def list_servers() -> list[dict]:
    return [
        dict(name=name, title=server.title, description=server.description,
             transport=server.transport)
        for name, server in SERVERS.items()
    ]


def list_tools(server: str) -> list[dict]:
    entries = []
    for tool in discover_tools(server):
        schema = tool.tool_call_schema
        required = schema.get("required", [])
        parameters = [
            dict(name=name, required=name in required, description=spec.get("description", ""))
            for name, spec in schema.get("properties", {}).items()
            if isinstance(spec, dict)
        ]
        entries.append(dict(
            name=tool.name, description=tool.description, parameters=parameters,
            requiresApproval=requires_approval(tool.name), allowedInAsk=allowed_in_ask(tool.name),
        ))
    return entries
