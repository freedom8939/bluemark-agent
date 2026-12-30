from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from ..client import MCPClient
from . import deploy, docs
from .amap import amap_client
from .local import local_client


@dataclass(frozen=True)
class Server:
    title: str
    description: str
    factory: Callable[[], MCPClient]
    transport: str = "本地示例"


SERVERS = {
    "docs": Server("文档检索", "搜索示例文档、查询 API 版本", partial(local_client, "docs", docs.TOOLS)),
    "deploy": Server("部署服务", "模拟部署和状态查询，不影响真实环境", partial(local_client, "deploy", deploy.TOOLS)),
    "amap": Server("高德地图", "查询天气、地点、距离与路线", amap_client, "远程服务"),
}
