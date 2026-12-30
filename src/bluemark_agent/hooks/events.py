from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Literal


EventName = Literal["submit", "before_tool", "after_tool", "stop"]


@dataclass
class Event:
    actor: str
    name: str = ""
    args: dict = field(default_factory=dict)
    detail: str = ""
    failed: bool = False


class Hooks:
    def __init__(self):
        self._handlers = defaultdict(list)

    def on(self, name: EventName, handler: Callable[[Event], str | None]):
        self._handlers[name].append(handler)

    def emit(self, name: EventName, event: Event):
        # 前置钩子抛出 PermissionError 时，分发器会立即停止本次工具执行。
        for handler in self._handlers[name]:
            message = handler(event)
            if name == "stop" and message:
                return message
        return None
