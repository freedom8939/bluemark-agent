import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class Fact(BaseModel):
    key: str = Field(
        min_length=1, max_length=80, description="稳定主题名，同一事项更新时复用旧 key"
    )
    kind: Literal["user", "feedback", "project", "reference"]
    body: str = Field(min_length=1, max_length=500)
    scope: Literal["persistent", "current_task"]
    evidence: str = Field(min_length=1, description="本轮用户输入里的原文证据")


class Extraction(BaseModel):
    facts: list[Fact] = Field(max_length=5)


class Selection(BaseModel):
    keys: list[str] = Field(max_length=5)


class MemoryStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS facts (key TEXT PRIMARY KEY, kind TEXT, body TEXT UNIQUE)"
            )

    def catalog(self) -> dict[str, str]:
        with closing(sqlite3.connect(self.path)) as db:
            return dict(db.execute("SELECT key, kind FROM facts ORDER BY key"))

    def recall(self, keys: list[str]) -> list[str]:
        with closing(sqlite3.connect(self.path)) as db:
            result = []
            for key in dict.fromkeys(keys[:5]):
                row = db.execute(
                    "SELECT body FROM facts WHERE key = ?", (key,)
                ).fetchone()
                if row:
                    result.append(row[0])
            return result

    def save(self, facts: list[Fact], user_text: str):
        # 同一主题覆盖旧事实，重复正文只存一条。整批事务提交，使中途失败能回滚。
        with closing(sqlite3.connect(self.path)) as db, db:
            for fact in facts:
                evidence = fact.evidence.strip()
                key = " ".join(fact.key.split()).casefold()
                body = " ".join(fact.body.split())
                if not key or not body or not evidence or evidence not in user_text:
                    continue
                if fact.scope != "persistent" or re.search(
                    r"本次|这次|仅本轮|这一次|当前任务|this (?:task|time|session)",
                    evidence,
                    re.I,
                ):
                    continue
                same = db.execute(
                    "SELECT key FROM facts WHERE body = ?", (body,)
                ).fetchone()
                if same and same[0] != key:
                    continue
                db.execute(
                    "INSERT INTO facts VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                    "SET kind = excluded.kind, body = excluded.body",
                    (key, fact.kind, body),
                )
