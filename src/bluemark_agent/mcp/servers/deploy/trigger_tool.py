def trigger(service: str) -> str:
    """模拟触发指定服务的部署，不影响真实环境。"""
    return f"[deploy] Triggered: {service}"
