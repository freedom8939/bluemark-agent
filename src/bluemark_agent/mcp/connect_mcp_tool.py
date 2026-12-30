from langchain_core.tools import StructuredTool

from .registry import MCPRegistry
from .servers import SERVERS


def connect_mcp_tool(registry: MCPRegistry) -> StructuredTool:
    return StructuredTool(
        name="connect_mcp",
        description="按需连接 MCP 服务，下一轮使用返回的工具。"
        + "。".join(f"{key}（{s.title}）{s.description}" for key, s in SERVERS.items()),
        args_schema={
            "type": "object",
            "properties": {"name": {"type": "string", "enum": list(SERVERS)}},
            "required": ["name"],
            "additionalProperties": False,
        },
        func=registry.connect,
    )
