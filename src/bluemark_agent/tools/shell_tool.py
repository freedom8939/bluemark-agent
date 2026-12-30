import os
import shutil
import signal
import subprocess
from pathlib import Path
from tempfile import TemporaryFile

from langchain_core.tools import tool


def shell_tool(root: Path):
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

    return shell
