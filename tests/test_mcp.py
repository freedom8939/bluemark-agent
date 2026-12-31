import asyncio
import os
import unittest
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

from langchain_core.messages import AIMessage
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

from bluemark_agent.core.loop import AgentLoop
from bluemark_agent.core.session import Session
from bluemark_agent.hooks.events import Hooks
from bluemark_agent.mcp.client import MCPClient
from bluemark_agent.mcp.registry import MCPRegistry
from bluemark_agent.mcp.servers import SERVERS, Server
from bluemark_agent.memory.store import Extraction
from bluemark_agent.permissions.mcp import mcp_permission_hook


def definition(name):
    return Tool(name=name, inputSchema={"type": "object", "properties": {}})


class MCPTest(unittest.TestCase):
    def setUp(self):
        self.remote = AsyncMock()

        @asynccontextmanager
        async def session():
            yield self.remote

        self.client = MCPClient("amap", session, secret="private-key")
        self.hooks = Hooks()
        self.loop = AgentLoop(Mock(), [], self.hooks, "主 Agent")
        self.registry = MCPRegistry(self.loop.register_tools)

    def connect(self, *tools):
        self.remote.list_tools.return_value = ListToolsResult(tools=list(tools))
        with patch.dict(SERVERS, amap=replace(SERVERS["amap"], factory=lambda: self.client)):
            return self.registry.connect("amap")

    def invoke(self, name, /, **args):
        return self.loop.dispatch({"id": "request-1", "name": "mcp__amap__" + name, "args": args})

    def test_server_catalog_is_only_in_tool_definition(self):
        model = Mock()
        model.bind_tools.return_value = model
        model.invoke.return_value = AIMessage(content="收到")
        model.with_structured_output.return_value.invoke.return_value = Extraction(facts=[])
        factory = Mock()
        extra = Server("航班服务", "查询航班动态", factory)
        with TemporaryDirectory() as root, patch.dict(SERVERS, flights=extra):
            session = Session(model, Path(root), lambda _: False, lambda _: None, Path(root))
            session.ask("你好")
            tool = session.agent.tools["connect_mcp"]
            system = model.invoke.call_args.args[0][0].content
            for name, server in SERVERS.items():
                self.assertIn(name, tool.args_schema["properties"]["name"]["enum"])
                self.assertIn(server.description, tool.description)
                self.assertNotIn(name, system)
                self.assertNotIn(server.title, system)
            factory.assert_not_called()

    def test_paging_idempotence_and_raw_name(self):
        self.remote.list_tools.side_effect = [
            ListToolsResult(tools=[definition("a.b")], nextCursor="next"),
            ListToolsResult(tools=[definition("weather")]),
        ]
        self.assertIn("mcp__amap__weather", self.connect())
        self.registry.connect("amap")
        self.assertEqual(self.remote.list_tools.await_count, 2)
        self.remote.call_tool.return_value = CallToolResult(content=[], structuredContent={"city": "北京"})
        self.hooks.on("before_tool", mcp_permission_hook(lambda *_: True, read_only=False))
        result = self.invoke("a_b", name="cannot_override")
        self.assertIn("北京", result.content)
        self.remote.call_tool.assert_awaited_once_with("a.b", {"name": "cannot_override"})

    def test_invalid_discovery_is_atomic(self):
        for item in (definition("a-b.c"), definition("t" * 64), Tool(name="bad", inputSchema={"type": "array"})):
            with self.assertRaises(ValueError):
                self.connect(definition("a-b_c"), item)
            self.assertEqual(self.loop.tools, {})
            self.assertEqual(self.registry.connected, {})

    def test_external_calls_need_approval_even_in_ask(self):
        self.connect(definition("maps_weather"), definition("unknown"))
        approve = Mock(return_value=False)
        self.hooks.on("before_tool", mcp_permission_hook(approve, read_only=True))
        self.assertEqual(self.invoke("unknown").status, "error")
        approve.assert_not_called()
        self.assertEqual(self.invoke("maps_weather", city="北京").status, "error")
        approve.assert_called_once_with("mcp__amap__maps_weather", {"city": "北京"})
        self.remote.call_tool.assert_not_awaited()

    def test_tool_and_transport_errors_are_redacted(self):
        self.connect(definition("maps_weather"))
        self.hooks.on("before_tool", mcp_permission_hook(lambda *_: True, read_only=True))
        self.remote.call_tool.side_effect = [
            CallToolResult(isError=True, content=[TextContent(type="text", text="bad private-key")]),
            RuntimeError("url?key=private-key"),
        ]
        for _ in range(2):
            result = self.invoke("maps_weather")
            self.assertEqual(result.status, "error")
            self.assertNotIn("private-key", result.content)
            self.assertEqual(result.tool_call_id, "request-1")

    def test_timeout(self):
        async def slow(**kwargs):
            await asyncio.sleep(1)

        self.client._timeout = 0.01
        self.remote.list_tools.side_effect = slow
        with self.assertRaisesRegex(RuntimeError, "超时"):
            self.connect()

    @patch.dict(os.environ, AMAP_MAPS_API_KEY="")
    def test_missing_key_does_not_break_local_servers(self):
        with self.assertRaisesRegex(RuntimeError, "AMAP_MAPS_API_KEY"):
            self.registry.connect("amap")
        self.assertIn("mcp__docs__search", self.registry.connect("docs"))
        with self.assertRaises(ValueError):
            self.registry.connect("other")
