from pathlib import Path

from .edit_file_tool import edit_file_tool
from .glob_files_tool import glob_files_tool
from .paths import workspace_path
from .read_file_tool import read_file_tool
from .shell_tool import shell_tool
from .write_file_tool import write_file_tool

__all__ = ["workspace_path", "workspace_tools"]


def workspace_tools(root: Path, *, visible=None):
    return [
        read_file_tool(root),
        glob_files_tool(root, visible=visible),
        write_file_tool(root),
        edit_file_tool(root),
        shell_tool(root),
    ]
