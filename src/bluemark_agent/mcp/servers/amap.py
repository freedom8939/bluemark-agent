import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlencode

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from ..client import MCPClient


def amap_client() -> MCPClient:
    key = os.getenv("AMAP_MAPS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("请在 .env 配置 AMAP_MAPS_API_KEY 并重启服务")

    @asynccontextmanager
    async def session() -> AsyncIterator[ClientSession]:
        url = "https://mcp.amap.com/mcp?" + urlencode({"key": key})
        async with streamable_http_client(url) as (read, write, _):
            async with ClientSession(read, write) as client:
                await client.initialize()
                yield client

    return MCPClient("amap", session, secret=key)
