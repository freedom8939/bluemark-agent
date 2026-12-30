from collections.abc import Callable

from langchain_core.tools import BaseTool

from .adapter import adapt_tool
from .servers import SERVERS


class MCPRegistry:
    def __init__(self, register: Callable[[list[BaseTool]], None]):
        self._register = register
        self.connected: dict[str, list[str]] = {}

    def connect(self, name: str) -> str:
        if name not in SERVERS:
            raise ValueError(f"未知 MCP 服务，可选项为 {', '.join(SERVERS)}")
        if name not in self.connected:
            client = SERVERS[name]()
            tools = [adapt_tool(client, definition) for definition in client.discover()]
            if not tools:
                raise ValueError(f"MCP 服务 {name} 未提供工具")
            self._register(tools)
            self.connected[name] = [tool.name for tool in tools]
        return f"MCP 服务 {name} 已连接，可用工具：{', '.join(self.connected[name])}"
