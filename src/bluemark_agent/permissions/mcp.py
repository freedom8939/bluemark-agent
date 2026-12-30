from collections.abc import Callable

from bluemark_agent.hooks.events import Event

MCPApproval = Callable[[str, dict], bool]

LOCAL_QUERIES = {"mcp__docs__search", "mcp__docs__get_version", "mcp__deploy__status"}
AMAP_QUERIES = {
    f"mcp__amap__maps_{name}" for name in (
        "weather", "geo", "regeocode", "ip_location", "distance", "around_search",
        "search_detail", "text_search", "direction_driving", "direction_walking",
        "direction_bicycling", "direction_transit_integrated",
    )
}


def requires_approval(name: str) -> bool:
    return name.startswith("mcp__") and name not in LOCAL_QUERIES


def allowed_in_ask(name: str) -> bool:
    return name in LOCAL_QUERIES or name in AMAP_QUERIES


def mcp_permission_hook(approve: MCPApproval | None, *, read_only: bool):
    def check(event: Event):
        if not requires_approval(event.name):
            return
        # 只信任宿主的权限配置，服务返回的 readOnlyHint 不参与授权。
        if read_only and not allowed_in_ask(event.name):
            raise PermissionError("Ask 模式仅允许已知的 MCP 查询工具")
        if approve is None or not approve(event.name, event.args):
            raise PermissionError("未获 MCP 调用许可，请勿重复请求")

    return check
