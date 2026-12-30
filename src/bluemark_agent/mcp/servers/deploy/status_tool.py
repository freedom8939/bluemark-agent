def status(service: str) -> str:
    """查询指定服务的模拟部署状态。"""
    return f"[deploy] {service}: running (v1.4.2)"
