import re


def slugify(text: str) -> str:
    """将标题转为小写，连续空白或标点转为一个连字符。"""
    return re.sub(r"[\W_]+", "-", text.casefold()).strip("-")
