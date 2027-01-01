from langchain_core.tools import StructuredTool

from .registry import MCPRegistry
from .servers import SERVERS


def connect_mcp_tool(registry: MCPRegistry) -> StructuredTool:
    return StructuredTool(
        name="connect_mcp",
        description="当前工具无法满足请求时，选择下列匹配的 MCP 服务连接，下一轮再调用返回的工具。\n"
        + "\n".join(f"{key}（{s.title}）{s.description}" for key, s in SERVERS.items()),
        args_schema={
            "type": "object",
            "properties": {"name": {"type": "string", "enum": list(SERVERS)}},
            "required": ["name"],
            "additionalProperties": False,
        },
        func=registry.connect,
    )
