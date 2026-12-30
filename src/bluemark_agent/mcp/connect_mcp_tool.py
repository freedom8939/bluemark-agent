from langchain_core.tools import StructuredTool

from .registry import MCPRegistry
from .servers import SERVERS


def connect_mcp_tool(registry: MCPRegistry) -> StructuredTool:
    return StructuredTool(
        name="connect_mcp",
        description=(
            "按需连接 MCP 服务，下一轮使用返回的工具。docs 模拟文档搜索与版本查询，"
            "deploy 模拟部署和状态查询，amap 通过高德地图查询天气、地点、距离与路线。"
        ),
        args_schema={
            "type": "object",
            "properties": {"name": {"type": "string", "enum": list(SERVERS)}},
            "required": ["name"],
            "additionalProperties": False,
        },
        func=registry.connect,
    )
