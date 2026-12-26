from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field


class Todo(BaseModel):
    content: str = Field(min_length=1)
    status: Literal["pending", "in_progress", "completed"]


class Plan:
    def __init__(self):
        self.items: list[Todo] = []

    def render(self) -> str:
        marks = {"pending": "[ ]", "in_progress": "[>]", "completed": "[x]"}
        return (
            "\n".join(f"{marks[item.status]} {item.content}" for item in self.items)
            or "（无待办）"
        )

    def as_tool(self):
        @tool
        def todo_write(todos: list[Todo]) -> str:
            """替换当前会话的完整任务清单，最多 20 项，同一时刻最多一项进行中。"""
            if len(todos) > 20 or sum(t.status == "in_progress" for t in todos) > 1:
                raise ValueError("最多 20 项且只能有一项正在进行")
            if any(not t.content.strip() for t in todos):
                raise ValueError("待办内容不能为空")
            # 全部校验通过后再替换，上一次有效计划不会被部分更新破坏。
            self.items = list(todos)
            return self.render()

        return todo_write
