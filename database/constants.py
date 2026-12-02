"""Shared constants for categories, tags, and packs."""

from __future__ import annotations

VALID_CATEGORIES = frozenset({"daily", "buddhist", "grammar"})

CATEGORY_LABELS = {
    "daily": "日常用语",
    "buddhist": "佛教用语",
    "grammar": "文法",
}

BUILTIN_TAGS: list[str] = [
    "名词",
    "动词",
    "形容词",
    "副词",
    "助词",
    "地名",
    "人名",
    "寺庙",
    "经典",
    "佛学术语",
    "学院用语",
    "厨房用品",
    "汽车零件",
    "料理",
    "语法点",
]