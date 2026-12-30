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


def mcp_permission_hook(approve: MCPApproval | None, *, read_only: bool):
    def check(event: Event):
        if not event.name.startswith("mcp__") or event.name in LOCAL_QUERIES:
            return
        # 只信任宿主的权限配置，服务返回的 readOnlyHint 不参与授权。
        if read_only and event.name not in AMAP_QUERIES:
            raise PermissionError("Ask 模式仅允许已知的 MCP 查询工具")
        if approve is None or not approve(event.name, event.args):
            raise PermissionError("未获 MCP 调用许可，请勿重复请求")

    return check
