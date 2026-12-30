from itertools import islice
from pathlib import Path

from langchain_core.tools import tool


def glob_files_tool(root: Path, *, visible=None):
    @tool
    def glob_files(pattern: str) -> str:
        """按相对路径模式查找文件，支持 **/*.py。"""
        if Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            raise ValueError("请使用工作区内的相对模式")
        matches = (
            p.relative_to(root).as_posix()
            for p in root.glob(pattern)
            if (visible is None or visible(p.relative_to(root)))
            and p.is_file() and p.resolve().is_relative_to(root)
        )
        return "\n".join(sorted(islice(matches, 200))) or "（无匹配）"

    return glob_files
