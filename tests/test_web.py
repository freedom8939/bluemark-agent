import json
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage
from bluemark_agent.memory.store import Extraction
from bluemark_agent.web import Handler, LocalServer, Workspace, task_error


def call(tool_name, **args):
    return AIMessage(content="", tool_calls=[dict(name=tool_name, args=args, id="tool1")])


class WebTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.model = Mock()
        self.model.bind_tools.return_value = self.model
        self.model.with_structured_output.return_value.invoke.return_value = Extraction(facts=[])
        self.app = Workspace(self.root, self.model, "offline")
        self.server = LocalServer(("127.0.0.1", 0), Handler)
        self.server.app = self.app
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.host = "127.0.0.1:%s" % self.server.server_port

    def post(self, route, *, status=200, origin=None, **data):
        conn = HTTPConnection(self.host, timeout=5)
        try:
            conn.request("POST", "/api/" + route, json.dumps(data), {
                "Origin": origin or "http://" + self.host, "X-Bluemark": "1",
            })
            res = conn.getresponse()
            self.assertEqual(res.status, status)
            if status == 200:
                return json.loads(res.read())
        finally:
            conn.close()

    def start(self, *steps, mode="agent", key=None):
        self.model.invoke.side_effect = [*steps, AIMessage(content="已完成")]
        self.key = self.post("start", id=key, query="测试任务", mode=mode)["id"]

    def wait(self, approval=False):
        until = time.monotonic() + 6
        while time.monotonic() < until:
            task = self.post("task", id=self.key)
            if ("approval" in task if approval else not task["running"]):
                return task
            time.sleep(.02)
        self.fail("任务未按预期推进")

    def test_approved_write_plan_and_resume(self):
        self.start(call("todo_write", todos=[{"content": "保存", "status": "in_progress"}]),
                   call("write_file", path="a.txt", content="蓝签"))
        approval = self.wait(True)["approval"]
        self.assertFalse((self.root / "a.txt").exists())
        self.post("approve", id=self.key, approval="stale", allow=True, status=400)
        self.post("approve", id=self.key, approval=approval["id"], allow=True)
        task = self.wait()
        self.assertEqual(task["plan"][0]["content"], "保存")
        self.assertEqual((self.root / "a.txt").read_text(encoding="utf-8"), "蓝签")
        self.server.app = Workspace(self.root, self.model, "offline")
        self.start(key=self.key)
        self.assertEqual(len(self.wait()["turns"]), 2)
        self.assertEqual(self.model.invoke.call_args.args[0][-2].content, "已完成")
        self.post("delete", id=self.key)
        self.assertEqual(self.post("info")["tasks"], [])

    def test_ask_and_web_file_policy(self):
        (self.root / ".env").write_text("secret")
        self.assertNotIn(".env", self.post("files"))
        self.start(call("write_file", path="bad", content="x"),
                   call("shell", command="echo bad"), call("read_file", path=".env"),
                   call("read_file", path="../outside"), mode="ask")
        steps = self.wait()["turns"][0]["steps"]
        self.assertEqual([s["status"] for s in steps], ["error"] * 4)
        self.assertFalse((self.root / "bad").exists())

    def test_reject_shell(self):
        self.start(call("shell", command="echo test"))
        approval = self.wait(True)["approval"]
        self.post("approve", id=self.key, approval=approval["id"], allow=False)
        turn = self.wait()["turns"][0]
        self.assertIn("用户拒绝", turn["steps"][0]["output"])
        self.assertEqual(turn["answer"], "已完成")

    def test_mcp_discovery_rebind_and_task_isolation(self):
        self.start(call("connect_mcp", name="docs"), call("mcp__docs__search", query="hooks"),
                   call("mcp__docs__get_version"), mode="ask")
        steps = self.wait()["turns"][0]["steps"]
        self.assertIn("Found 3 results for 'hooks'", steps[1]["output"])
        self.assertEqual(steps[2]["output"], "[docs] API v2.1.0")
        before, after = self.model.bind_tools.call_args_list
        self.assertNotIn("mcp__docs__search", {t.name for t in before.args[0]})
        self.assertIn("mcp__docs__search", {t.name for t in after.args[0]})
        self.start(call("mcp__docs__get_version"), key=self.key)
        self.assertEqual(self.wait()["turns"][-1]["steps"][0]["status"], "done")
        self.start()
        self.wait()
        self.assertNotIn("mcp__docs__search", {t.name for t in self.model.bind_tools.call_args.args[0]})

    @patch.dict("os.environ", AMAP_MAPS_API_KEY="")
    def test_mcp_catalog_does_not_run_tools_or_change_tasks(self):
        with patch("bluemark_agent.mcp.client.MCPClient.discover") as discover:
            services = self.post("mcp/servers")
            self.assertEqual([s["name"] for s in services], ["docs", "deploy", "amap"])
            discover.assert_not_called()
        with patch("bluemark_agent.mcp.client.MCPClient.call") as invoke:
            tools = self.post("mcp/tools", name="deploy")
            self.assertEqual(len(tools), 2)
            trigger = next(t for t in tools if t["name"] == "mcp__deploy__trigger")
            self.assertTrue(trigger["requiresApproval"])
            self.assertFalse(trigger["allowedInAsk"])
            self.assertIn("模拟", trigger["description"])
            self.assertEqual(trigger["parameters"][0]["name"], "service")
            self.assertTrue(trigger["parameters"][0]["required"])
            self.post("mcp/tools", name="amap", status=400)
            self.post("mcp/tools", name="unknown", status=400)
            self.assertEqual(len(self.post("mcp/tools", name="docs")), 2)
            invoke.assert_not_called()
        self.assertEqual(self.post("info")["tasks"], [])
        self.model.bind_tools.assert_not_called()

    def test_mcp_approval_and_ask_mode(self):
        self.start(call("connect_mcp", name="deploy"), call("mcp__deploy__status", service="api"),
                   call("mcp__deploy__trigger", service="api"), mode="ask")
        steps = self.wait()["turns"][0]["steps"]
        self.assertIn("running", steps[1]["output"])
        self.assertEqual(steps[2]["status"], "error")
        for allow in (False, True):
            self.start(call("mcp__deploy__trigger", service="api"), key=self.key)
            approval = self.wait(True)["approval"]
            self.assertEqual(approval["action"], "mcp")
            self.assertEqual(approval["content"]["tool"], "mcp__deploy__trigger")
            self.post("approve", id=self.key, approval=approval["id"], allow=allow)
            step = self.wait()["turns"][-1]["steps"][0]
            self.assertEqual(step["status"], "done" if allow else "error")
            self.assertEqual("Triggered" in step["output"], allow)

    def test_delegate_inherits_read_only_and_filters_files(self):
        (self.root / ".env").write_text("secret")
        (self.root / "entry.py").write_text("pass")
        self.start(call("delegate", task="review"),
                   call("write_file", path="bad", content="x"),
                   call("glob_files", pattern="*"),
                   AIMessage(content="checked"), mode="ask")
        steps = self.wait()["turns"][0]["steps"]
        self.assertEqual(steps[0]["output"], "checked")
        self.assertEqual(steps[1]["actor"], "子 Agent")
        self.assertEqual(steps[1]["status"], "error")
        self.assertEqual(steps[2]["output"], "entry.py")
        self.assertFalse((self.root / "bad").exists())

    def test_cancel_while_waiting(self):
        self.start(call("write_file", path="bad", content="x"))
        self.wait(True)
        self.post("start", query="并发", mode="agent", status=400)
        self.post("stop", id=self.key)
        self.assertIn("停止", self.wait()["turns"][0]["error"])
        self.assertFalse((self.root / "bad").exists())

    def test_origin_guard(self):
        self.post("info", origin="https://example.org", status=403)

    def test_second_listener_rejected(self):
        with self.assertRaises(OSError):
            with LocalServer(self.server.server_address, Handler):
                pass
        self.assertEqual(self.post("info")["model"], "offline")

    def test_wrapped_socket_denial(self):
        blocked = PermissionError("sensitive request")
        blocked.winerror = 10013
        wrapped = RuntimeError("sensitive header")
        wrapped.__cause__ = blocked
        message = task_error(wrapped)
        self.assertIn("10013", message)
        self.assertNotIn("sensitive", message)
