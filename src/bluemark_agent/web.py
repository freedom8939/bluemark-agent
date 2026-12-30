"""Local, single-user HTTP adapter for the CLI's Session."""
import argparse
import errno
import json
import mimetypes
import os
import socket
import sqlite3
import subprocess
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import messages_from_dict, messages_to_dict

from bluemark_agent.core.session import Session
from bluemark_agent.mcp import catalog
from bluemark_agent.memory.store import MemoryStore
from bluemark_agent.planning.todos import Todo
from bluemark_agent.skills.catalog import SkillCatalog
from bluemark_agent.tools.workspace import workspace_path

SKILLS = Path(__file__).parent / "skills/builtin"
DIST = Path(__file__).resolve().parents[2] / "web/dist"
SKIP = {".git", ".bluemark", ".venv", ".idea", "__pycache__", "node_modules", "dist", "build"}


def hidden(name):
    return name.lower() in SKIP or name.lower().startswith(".env")


def visible(path):
    return not any(hidden(part) for part in path.parts)


def files(root):
    result = []
    for directory, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not hidden(d))
        for name in sorted(names):
            path = Path(directory) / name
            if not hidden(name) and not path.is_symlink():
                result.append(path.relative_to(root).as_posix())
                if len(result) == 5000:
                    return result
    return result


def branch(root):
    try:
        return subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=root, timeout=3,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8"
        ).strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""


class Stopped(Exception):
    pass


def task_error(exc):
    # The SDK wraps socket failures in multiple layers. Never send raw exception
    # text to the browser, since it can contain request headers or model input.
    cause = exc
    for _ in range(12):
        if cause is None:
            break
        if getattr(cause, "winerror", None) == 10013:
            return "Windows 阻止了后端的网络连接（WinError 10013）。请检查启动服务的终端是否允许联网，并确认只有一个 Bluemark 服务在运行。"
        if isinstance(cause, socket.gaierror):
            return "无法解析模型服务域名，请检查 ANTHROPIC_BASE_URL 和 DNS 设置。"
        cause = cause.__cause__ or cause.__context__
    return f"任务执行失败（{type(exc).__name__}），请检查模型配置与网络后重试。"


class Run:
    """One turn. Only the worker waits for approval, never the HTTP thread."""

    def __init__(self, app, task, mode):
        self.app = app
        self.task = task
        self.mode = mode
        self.turn = task["turns"][-1]
        self.cancelled = False
        self.decision = threading.Event()
        self.allowed = False
        self.steps = {}

    def check(self, *_):
        if self.cancelled:
            raise Stopped

    def confirm(self, action, content):
        with self.app.lock:
            self.check()
            self.allowed = False
            self.decision.clear()
            self.task["approval"] = dict(id=uuid4().hex, action=action, content=content)
        answered = self.decision.wait(300)
        with self.app.lock:
            self.task.pop("approval", None)
            self.check()
            return answered and self.allowed

    def before(self, event):
        self.check()
        args = event.args
        name = event.name
        label = next((args[k] for k in ("path", "pattern", "command", "task", "name", "service", "query", "city") if k in args), "")
        step = dict(actor=event.actor, name=name, label=str(label)[:500], status="running")
        with self.app.lock:
            self.steps[id(event)] = step
            self.turn["steps"].append(step)
        if name in {"write_file", "edit_file", "shell"} and self.mode == "ask":
            raise PermissionError("只读问答模式禁止修改文件和执行命令")
        if name in {"read_file", "write_file", "edit_file"}:
            path = workspace_path(self.app.root, args["path"])
            if not visible(path.relative_to(self.app.root)):
                raise PermissionError("Web 模式不开放环境配置或内部目录")
            if name != "read_file" and not self.confirm(name, args):
                raise PermissionError("未获写入许可，请勿重复请求")

    def after(self, event):
        with self.app.lock:
            step = self.steps.pop(id(event), None)
            if step:
                step.update(status="error" if event.failed else "done", output=event.detail[:4000])
            self.task["plan"] = [t.model_dump() for t in self.session.plan.items]
        self.check()

    def answer(self, text):
        self.check()
        with self.app.lock:
            self.turn["answer"] = text

    def execute(self, history):
        original = self.task["plan"]
        try:
            self.session = Session(
                self.app.model, self.app.root,
                lambda command: self.confirm("shell", {"command": command}),
                lambda _: None, SKILLS, before_tool=self.before, visible=visible,
                approve_mcp=lambda name, args: self.confirm(
                    "mcp", {"tool": name, "arguments": json.dumps(args, ensure_ascii=False, indent=2)}
                ),
                read_only=self.mode == "ask",
            )
            self.session.history = messages_from_dict(history)
            self.session.plan.items = [Todo(**item) for item in original]
            self.session.hooks.on("after_tool", self.after)
            self.session.hooks.on("stop", self.check)
            for name in self.task.get("mcp_servers", []):
                self.check()
                try:
                    self.session.mcp.connect(name)
                except (ValueError, RuntimeError):
                    # 外部服务离线时仍允许继续原对话，模型可按需重新连接。
                    continue
            instructions = "\n当前为 Web 模式，禁止访问 .env、.git、.bluemark 等内部文件。"
            if self.mode == "ask":
                instructions += "本轮只读，禁止调用写入、编辑及 shell 工具，委派时也要注明。"
            self.session.ask(self.turn["query"], instructions=instructions, on_answer=self.answer)
            history = messages_to_dict(self.session.history)
            self.task["mcp_servers"] = list(self.session.mcp.connected)
        except Stopped:
            self.turn["error"] = "任务已停止，之前完成的操作会保留。"
        except Exception as exc:
            self.turn["error"] = task_error(exc)
        finally:
            with self.app.lock:
                if "error" in self.turn:
                    self.task["plan"] = original
                for step in self.steps.values():
                    step.update(status="error", output="已中断")
                self.task.pop("approval", None)
                self.task.pop("stopping", None)
                self.task["running"] = False
                self.app.active = None
                try:
                    self.app.save(self.task, history)
                except (TypeError, ValueError, sqlite3.Error):
                    self.turn["error"] = "任务未能保存，请检查本地数据库和磁盘空间。"


class Workspace:
    def __init__(self, root, model, model_id):
        self.root = root.resolve(strict=True)
        self.model = model
        self.model_id = model_id
        self.active = None
        self.lock = threading.Lock()
        self.memory = MemoryStore(workspace_path(self.root, ".bluemark/memory.sqlite3"))
        self.db = workspace_path(self.root, ".bluemark/tasks.sqlite3")
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, title TEXT, updated REAL, data TEXT, history TEXT)")

    def save(self, task, history):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT OR REPLACE INTO tasks VALUES (?,?,?,?,?)", (
                task["id"], task["title"], task["updated"], json.dumps(task), json.dumps(history)
            ))

    def load(self, key):
        if self.active and self.active.task["id"] == key:
            return self.active.task, None
        with closing(sqlite3.connect(self.db)) as db:
            row = db.execute("SELECT data,history FROM tasks WHERE id=?", (key,)).fetchone()
        if row is None:
            raise ValueError("未找到任务")
        return json.loads(row[0]), json.loads(row[1])

    def tasks(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.row_factory = sqlite3.Row
            items = [dict(r) for r in db.execute("SELECT id,title,updated FROM tasks ORDER BY updated DESC")]
        if self.active:
            task = self.active.task
            current = {k: task[k] for k in ("id", "title", "updated", "running")}
            items = [current] + [t for t in items if t["id"] != task["id"]]
        return items

    def handle(self, route, data):
        # Called under lock so snapshots and approval decisions are atomic.
        key = data.get("id")
        if route == "info":
            return dict(root=str(self.root), name=self.root.name, branch=branch(self.root),
                        model=self.model_id, ready=self.model is not None, tasks=self.tasks(),
                        skills=[dict(name=k, description=v[0]) for k,v in SkillCatalog(SKILLS).entries.items()])
        if route == "files":
            return files(self.root)
        if route == "memory":
            return [dict(key=k, kind=v, body=body) for k,v in self.memory.catalog().items()
                    for body in self.memory.recall([k])]
        if route == "task":
            return self.load(key)[0]
        if route == "start":
            if self.active:
                raise ValueError("工作区有任务正在运行，请先完成或停止该任务")
            if not self.model:
                raise ValueError("请在 .env 配置 MODEL_ID 和 ANTHROPIC_API_KEY 后重启服务")
            query = data.get("query", "").strip()
            mode = data.get("mode")
            if not query or len(query) > 24000 or mode not in ("agent", "ask"):
                raise ValueError("请检查任务模式，输入 1 至 24000 个字符")
            task, history = self.load(key) if key else (
                dict(id=uuid4().hex, title=query.splitlines()[0][:60], turns=[], plan=[]), []
            )
            task.update(updated=time.time(), running=True)
            task["turns"].append(dict(query=query, mode=mode, steps=[]))
            self.active = Run(self, task, mode)
            threading.Thread(target=self.active.execute, args=(history,), daemon=True).start()
            return task
        if route == "delete":
            if self.active and self.active.task["id"] == key:
                raise ValueError("请先停止任务")
            with closing(sqlite3.connect(self.db)) as db, db:
                db.execute("DELETE FROM tasks WHERE id=?", (key,))
            return self.tasks()
        run = self.active
        if not run or key != run.task["id"]:
            raise ValueError("任务已经结束")
        if route == "stop":
            run.cancelled = True
            run.task["stopping"] = True
        elif route == "approve":
            approval = run.task.get("approval")
            if not approval or approval["id"] != data.get("approval"):
                raise ValueError("确认请求已失效")
            run.allowed = data.get("allow") is True
        else:
            raise ValueError("未知操作")
        run.task.pop("approval", None)
        run.decision.set()
        return run.task


class LocalServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets two live HTTP servers share a port, even
    # though task state and pending approvals belong to just one process.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, content, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        route = urlsplit(self.path).path
        path = (DIST / ("index.html" if route == "/" else route.lstrip("/"))).resolve()
        if not path.is_relative_to(DIST) or not path.is_file():
            return self.send_error(404, "Build web/ with pnpm build first")
        self.respond(200, path.read_bytes(), mimetypes.guess_type(path)[0] or "application/octet-stream")

    def do_POST(self):
        host = self.headers.get("Host", "")
        if (host.split(":")[0] not in {"127.0.0.1", "localhost"}
                or self.headers.get("Origin") != "http://" + host
                or self.headers.get("X-Bluemark") != "1" or not self.path.startswith("/api/")):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 200000:
                raise ValueError("请求长度无效")
            body = json.loads(self.rfile.read(size))
            route = self.path[5:]
            # 远程工具发现不占用任务锁，等待高德响应时仍可审批、停止任务。
            if route == "mcp/servers":
                payload = json.dumps(catalog.list_servers()).encode()
            elif route == "mcp/tools":
                try:
                    payload = json.dumps(catalog.list_tools(body.get("name"))).encode()
                except RuntimeError as exc:
                    return self.respond(400, json.dumps({"error": str(exc)}).encode())
            else:
                with self.server.app.lock:
                    payload = json.dumps(self.server.app.handle(route, body)).encode()
            self.respond(200, payload)
        except (ValueError, AttributeError, TypeError, sqlite3.Error) as exc:
            self.respond(400, json.dumps({"error": str(exc)}).encode())

    def log_request(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description="Bluemark 本地 Web 工作台")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args()
    load_dotenv(args.env_file)
    name = os.getenv("MODEL_ID", "")
    model = None
    if name and os.getenv("ANTHROPIC_API_KEY"):
        model = ChatAnthropic(model=name, max_tokens=4096, timeout=60, max_retries=1)
    try:
        server = LocalServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE or getattr(exc, "winerror", None) in (10013, 10048):
            parser.error(
                f"无法监听 127.0.0.1:{args.port}，端口已占用或被系统限制。"
                "请检查已有服务，或使用 --port 指定其他端口。"
            )
        raise
    with server:
        server.app = Workspace(args.workspace, model, name)
        print(f"Bluemark http://127.0.0.1:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
