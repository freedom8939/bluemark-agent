from pathlib import Path

from langchain_core.tools import tool

from .paths import workspace_path


def write_file_tool(root: Path):
    @tool
    def write_file(path: str, content: str) -> str:
        """创建或覆盖 UTF-8 文件，必要时创建父目录。"""
        target = workspace_path(root, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"已写入 {path}"

    return write_file
