from langchain_core.messages import HumanMessage
from langchain_core.tools import tool

from bluemark_agent.core.loop import AgentLoop


def delegation_tool(model, workspace_tools, hooks):
    child = AgentLoop(model, workspace_tools, hooks, "子 Agent")

    @tool
    def delegate(task: str) -> str:
        """委派一个有明确交付物的子任务，返回子 Agent 的最终摘要。"""
        # 每次委派新建历史。子 Agent 共享工作目录和权限规则，只持有基础工具。
        return child.run(
            "你是编码子 Agent。只处理给定子任务。报告发现、文件位置和验证结果。",
            [HumanMessage(content=task)],
            max_steps=12,
        )

    return delegate
