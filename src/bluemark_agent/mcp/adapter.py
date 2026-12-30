import re

from langchain_core.tools import StructuredTool
from mcp.types import Tool

from .client import MCPClient


def adapt_tool(client: MCPClient, definition: Tool) -> StructuredTool:
    raw = definition.name
    if not raw.strip() or not client.name.strip():
        raise ValueError("MCP 服务和工具名不能为空")
    name = re.sub(r"[^a-zA-Z0-9_-]", "_", f"mcp__{client.name}__{raw}")
    if len(name) > 64:
        raise ValueError(f"MCP 工具名超过 64 个字符：{name}")
    schema = definition.inputSchema
    if schema.get("type") != "object" or not isinstance(schema.get("properties", {}), dict):
        raise ValueError(f"MCP 工具 {name} 的参数必须是对象")

    def invoke(**arguments) -> str:
        return client.call(raw, arguments)

    return StructuredTool(
        name=name, description=definition.description or raw, args_schema=schema, func=invoke,
    )
