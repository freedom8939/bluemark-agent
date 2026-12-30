from pathlib import Path

from langchain_core.tools import tool

from .paths import workspace_path


def edit_file_tool(root: Path):
    @tool
    def edit_file(path: str, old_text: str, new_text: str) -> str:
        """精确替换文件里唯一匹配的文本片段。"""
        target = workspace_path(root, path)
        original = target.read_text(encoding="utf-8")
        if not old_text or original.count(old_text) != 1:
            raise ValueError("请提供唯一且非空的旧文本")
        target.write_text(original.replace(old_text, new_text, 1), encoding="utf-8")
        return f"已更新 {path}"

    return edit_file
