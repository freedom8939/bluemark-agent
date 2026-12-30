from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial

from mcp import ClientSession
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from ..client import MCPClient


def local_client(name: str, tools: tuple[Callable, ...]) -> MCPClient:
    return MCPClient(name, partial(local_session, name, tools))


@asynccontextmanager
async def local_session(name: str, tools: tuple[Callable, ...]) -> AsyncIterator[ClientSession]:
    server = FastMCP(name, log_level="WARNING")
    for handler in tools:
        server.add_tool(handler, structured_output=False)
    async with create_connected_server_and_client_session(server) as session:
        yield session
