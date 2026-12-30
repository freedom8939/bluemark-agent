from collections.abc import Callable

from langchain_core.tools import BaseTool

from .adapter import adapt_tool
from .servers import SERVERS


def discover_tools(name: str) -> list[BaseTool]:
    if not isinstance(name, str) or name not in SERVERS:
        raise ValueError(f"未知 MCP 服务，可选项为 {', '.join(SERVERS)}")
    client = SERVERS[name].factory()
    tools = [adapt_tool(client, definition) for definition in client.discover()]
    if len({tool.name for tool in tools}) != len(tools):
        raise ValueError(f"MCP 服务 {name} 存在工具名冲突")
    return tools


class MCPRegistry:
    def __init__(self, register: Callable[[list[BaseTool]], None]):
        self._register = register
        self.connected: dict[str, list[str]] = {}

    def connect(self, name: str) -> str:
        if name not in self.connected:
            tools = discover_tools(name)
            if not tools:
                raise ValueError(f"MCP 服务 {name} 未提供工具")
            self._register(tools)
            self.connected[name] = [tool.name for tool in tools]
        return f"MCP 服务 {name} 已连接，可用工具：{', '.join(self.connected[name])}"
