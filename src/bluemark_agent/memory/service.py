import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from bluemark_agent.memory.store import Extraction, MemoryStore, Selection


class Memory:
    def __init__(self, store: MemoryStore, model):
        self.store = store
        self.selector = model.with_structured_output(Selection)
        self.extractor = model.with_structured_output(Extraction)

    def recall(self, query: str) -> str:
        catalog = self.store.catalog()
        if not catalog:
            return ""
        try:
            choice = self.selector.invoke(
                [
                    SystemMessage(
                        content="根据当前请求从主题索引中选出最多五个相关 key，无关时返回空数组。"
                    ),
                    HumanMessage(
                        content=json.dumps(
                            {"索引": catalog, "请求": query}, ensure_ascii=False
                        )
                    ),
                ]
            )
            keys = choice.keys
        except Exception:
            # 结构化选择失败时，用中文相邻字对和英文单词匹配主题名。
            terms = set(re.findall(r"[a-z0-9_]+", query.casefold()))
            terms.update(re.findall(r"(?=([\u4e00-\u9fff]{2}))", query))
            ranked = sorted(
                catalog,
                key=lambda key: sum(t in key.casefold() for t in terms),
                reverse=True,
            )
            keys = [key for key in ranked if any(t in key.casefold() for t in terms)][
                :5
            ]
        return "\n".join(self.store.recall(keys))

    def learn(self, query: str, answer: str):
        # 只接受有用户原文支持的长期事实，助手提出的猜测不会单独成为记忆。
        result = self.extractor.invoke(
            [
                SystemMessage(
                    content=(
                        "从本轮对话提取可跨会话复用的偏好、反馈和项目事实。证据必须逐字摘自用户输入。"
                        "跳过临时任务、密钥和推测，无合适事实返回空列表。用描述性的主题作为 key；"
                        "同一主题复用索引中的 key，以最新事实更新，避免重复记录。"
                    )
                ),
                HumanMessage(
                    content=json.dumps(
                        {
                            "已有主题": self.store.catalog(),
                            "用户": query,
                            "回答": answer,
                        },
                        ensure_ascii=False,
                    )
                ),
            ]
        )
        self.store.save(result.facts, query)
