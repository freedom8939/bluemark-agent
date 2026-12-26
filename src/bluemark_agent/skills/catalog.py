from pathlib import Path

from langchain_core.tools import tool


class SkillCatalog:
    """使用 name、description 两个单行字段，正文在工具调用时读取。"""

    def __init__(self, directory: Path):
        self.entries = {}
        for path in sorted(directory.glob("*/SKILL.md")):
            with path.open(encoding="utf-8") as stream:
                if stream.readline().strip() != "---":
                    raise ValueError(f"缺少技能元数据: {path}")
                fields = {}
                for line in stream:
                    if line.strip() == "---":
                        break
                    key, _, value = line.partition(":")
                    fields[key.strip()] = value.strip()
                else:
                    raise ValueError(f"技能元数据未闭合: {path}")
            name = fields.get("name")
            if not name or not fields.get("description") or name in self.entries:
                raise ValueError(f"技能元数据缺失或重名: {path}")
            self.entries[name] = (fields["description"], path)

    def catalog(self) -> str:
        return "\n".join(
            f"- {name}: {desc}" for name, (desc, _) in self.entries.items()
        )

    def as_tool(self):
        @tool
        def load_skill(name: str) -> str:
            """按目录中的技能名称加载完整 SKILL.md。"""
            if name not in self.entries:
                raise ValueError(f"未知技能 {name}")
            return self.entries[name][1].read_text(encoding="utf-8")

        return load_skill
