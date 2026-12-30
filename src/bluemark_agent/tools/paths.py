from pathlib import Path


def workspace_path(root: Path, name: str) -> Path:
    """解析符号链接之后再判断边界，避免链接把文件工具引到工作区之外。"""
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise PermissionError("路径超出工作区")
    return path
