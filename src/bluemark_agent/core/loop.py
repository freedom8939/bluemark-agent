from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool

from bluemark_agent.hooks.events import Event, Hooks


class AgentLoop:
    def __init__(
        self, model: BaseChatModel, tools: list[BaseTool], hooks: Hooks, actor: str
    ):
        self._model = model
        self.tools: dict[str, BaseTool] = {}
        self.register_tools(tools)
        self.hooks = hooks
        self.actor = actor

    def register_tools(self, tools: list[BaseTool]) -> None:
        updated = self.tools.copy()
        for tool in tools:
            if tool.name in updated:
                raise ValueError(f"工具名冲突：{tool.name}")
            updated[tool.name] = tool
        self.tools = updated
        self._bound_model = None

    def dispatch(self, call: dict) -> ToolMessage:
        name, args = call["name"], call["args"]
        event = Event(self.actor, name, args)
        status = "success"
        try:
            handler = self.tools.get(name)
            if handler is None:
                raise ValueError(f"未知工具 {name}")
            self.hooks.emit("before_tool", event)
            output = str(handler.invoke(args))
        except Exception as exc:
            # 权限拒绝、参数错误也是模型需要看到的结果，否则它会等待缺失的调用。
            status = "error"
            output = f"{type(exc).__name__}: {exc}"
        event.detail = output
        event.failed = status == "error"
        self.hooks.emit("after_tool", event)
        if len(output) > 12000:
            output = output[:12000] + "\n（结果已截断，请缩小查询范围）"
        return ToolMessage(
            content=output, tool_call_id=call["id"], name=name, status=status
        )

    def run(self, system: str, history: list[BaseMessage], max_steps: int) -> str:
        calls = 0
        rounds_since_plan = 0
        for _ in range(max_steps):
            instructions = system
            if "todo_write" in self.tools and rounds_since_plan >= 3:
                instructions += "\n连续三轮使用工具后，请检查计划并更新进度。"
                rounds_since_plan = 0
            if self._bound_model is None:
                self._bound_model = self._model.bind_tools(list(self.tools.values()))
            reply: AIMessage = self._bound_model.invoke(
                [SystemMessage(content=instructions), *history]
            )
            if reply.invalid_tool_calls:
                raise ValueError("模型返回了无法解析的工具参数，请重试本轮任务")
            if any(not call.get("id") for call in reply.tool_calls):
                raise ValueError("模型返回的工具调用缺少 ID")
            history.append(reply)
            if not reply.tool_calls:
                answer = str(reply.text).strip()
                if not answer:
                    raise ValueError("模型未返回回答或工具调用")
                follow_up = self.hooks.emit(
                    "stop", Event(self.actor, detail=f"工具调用 {calls} 次")
                )
                if follow_up:
                    history.append(HumanMessage(content=follow_up))
                    continue
                return answer
            # 单次模型响应可以要求多个工具。逐项配对 ID，全部回填后再调用模型。
            rounds_since_plan += 1
            for call in reply.tool_calls:
                result = self.dispatch(call)
                history.append(result)
                if result.name == "todo_write" and result.status == "success":
                    rounds_since_plan = 0
                calls += 1

        self.hooks.emit("stop", Event(self.actor, detail="达到轮数上限"))
        raise RuntimeError(f"{self.actor} 已达到 {max_steps} 轮上限，任务可能尚未完成")
