import asyncio
import json
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from mcp import ClientSession, types


class MCPClient:
    def __init__(
        self, name: str, session: Callable[[], AbstractAsyncContextManager[ClientSession]],
        *, secret: str = "", timeout: float = 30,
    ):
        self.name = name
        self._session = session
        self._secret = secret
        self._timeout = timeout

    def _redact(self, value: str) -> str:
        return value.replace(self._secret, "***") if self._secret else value

    def _request(self, operation):
        # 会话与异步传输必须在同一事件循环内创建和关闭。
        async def run():
            async with self._session() as session:
                return await operation(session)

        try:
            return asyncio.run(asyncio.wait_for(run(), self._timeout))
        except TimeoutError:
            raise RuntimeError(f"MCP 服务 {self.name} 请求超时") from None
        except Exception as exc:
            # 传输异常可能包含带密钥的完整 URL。
            raise RuntimeError(
                f"MCP 服务 {self.name} 请求失败（{type(exc).__name__}），请检查网络和服务配置"
            ) from None

    def discover(self) -> list[types.Tool]:
        async def list_all(session):
            tools = []
            cursor = None
            seen = set()
            while True:
                page = await session.list_tools(cursor=cursor)
                tools.extend(page.tools)
                cursor = page.nextCursor
                if not cursor:
                    return tools
                if cursor in seen:
                    raise ValueError("重复的 MCP 分页游标")
                seen.add(cursor)

        tools = self._request(list_all)
        if self._secret:
            for tool in tools:
                if self._secret in tool.model_dump_json():
                    raise ValueError("MCP 工具定义包含敏感信息，已拒绝加载")
        return tools

    def call(self, name: str, arguments: dict) -> str:
        result = self._request(lambda session: session.call_tool(name, arguments))
        text = "\n".join(item.text for item in result.content if item.type == "text")
        if not text and result.structuredContent is not None:
            text = json.dumps(result.structuredContent, ensure_ascii=False)
        text = self._redact(text)
        if result.isError:
            raise RuntimeError(text or f"MCP 工具 {name} 执行失败")
        return text or "（工具未返回文本）"
