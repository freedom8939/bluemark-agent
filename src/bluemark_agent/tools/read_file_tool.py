from itertools import islice
from pathlib import Path

from langchain_core.tools import tool

from .paths import workspace_path


def read_file_tool(root: Path):
    @tool
    def read_file(path: str, start_line: int = 1, limit: int = 200) -> str:
        """按行读取 UTF-8 文件，行号从 1 开始。"""
        if start_line < 1 or not 1 <= limit <= 500:
            raise ValueError("起始行须为正数，每次最多读 500 行")
        with workspace_path(root, path).open(encoding="utf-8") as source:
            lines = islice(source, start_line - 1, start_line - 1 + limit)
            return "".join(lines) or "（本段为空）"

    return read_file
