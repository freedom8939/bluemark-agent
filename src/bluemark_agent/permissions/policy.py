import re
from pathlib import Path
from typing import Callable

from bluemark_agent.hooks.events import Event
from bluemark_agent.tools.workspace import workspace_path


DENIED_COMMAND = re.compile(
    r"\b(?:sudo|shutdown|reboot|mkfs|dd)\b|\brm\s+-[^\s]*r[^\s]*\s+/(\s|$)", re.I
)


def permission_hook(root: Path, approve: Callable[[str], bool]):
    def check(event: Event):
        if event.name in {"read_file", "write_file", "edit_file"}:
            workspace_path(root, event.args["path"])
        if event.name == "shell":
            command = event.args["command"]
            if DENIED_COMMAND.search(command):
                raise PermissionError("命中命令拒绝规则")
            # shell 的 cwd 无法隔离进程，因此所有命令都交给用户确认。
            if not approve(command):
                raise PermissionError("用户拒绝执行命令，请尊重该决定")

    return check
