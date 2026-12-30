import os
import shutil
import signal
import subprocess
from itertools import islice
from pathlib import Path
from tempfile import TemporaryFile

from langchain_core.tools import tool


def workspace_path(root: Path, name: str) -> Path:
    """解析符号链接之后再判断边界，避免链接把文件工具引到工作区之外。"""
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise PermissionError("路径超出工作区")
    return path


def workspace_tools(root: Path, *, visible=None):
    @tool
    def read_file(path: str, start_line: int = 1, limit: int = 200) -> str:
        """按行读取 UTF-8 文件，行号从 1 开始。"""
        if start_line < 1 or not 1 <= limit <= 500:
            raise ValueError("起始行须为正数，每次最多读 500 行")
        with workspace_path(root, path).open(encoding="utf-8") as source:
            lines = islice(source, start_line - 1, start_line - 1 + limit)
            return "".join(lines) or "（本段为空）"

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

    @tool
    def write_file(path: str, content: str) -> str:
        """创建或覆盖 UTF-8 文件，必要时创建父目录。"""
        target = workspace_path(root, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"已写入 {path}"

    @tool
    def edit_file(path: str, old_text: str, new_text: str) -> str:
        """精确替换文件里唯一匹配的文本片段。"""
        target = workspace_path(root, path)
        original = target.read_text(encoding="utf-8")
        if not old_text or original.count(old_text) != 1:
            raise ValueError("请提供唯一且非空的旧文本")
        target.write_text(original.replace(old_text, new_text, 1), encoding="utf-8")
        return f"已更新 {path}"

    @tool
    def shell(command: str) -> str:
        """经用户确认后在工作目录运行 POSIX shell 命令，返回退出码和合并输出。"""
        executable = "/bin/sh"
        if os.name == "nt":
            git = shutil.which("git.exe")
            bash = Path(git).parent.parent / "bin/bash.exe" if git else None
            if not bash or not bash.is_file():
                raise FileNotFoundError("Windows 下需安装 Git for Windows 并将 git 加入 PATH")
            executable = str(bash)
        with TemporaryFile() as output:
            process = subprocess.Popen(
                [executable, "-c", command],
                cwd=root,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=os.name != "nt",
            )
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"])
                    process.kill()
                else:
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise TimeoutError("命令超过 30 秒，已终止进程组")
            output.seek(0)
            data = output.read(16001)
            result = data[:16000].decode(errors="replace")
            if len(data) > 16000:
                result += "\n（输出已截断）"
            return f"退出码 {process.returncode}\n{result}"

    return [read_file, glob_files, write_file, edit_file, shell]
