"""Word pack registry — add JSON/seed packs here over time."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WordPackInfo:
    key: str
    name_zh: str
    description: str
    status: str  # bundled | planned | installed


WORD_PACKS: list[WordPackInfo] = [
    WordPackInfo("core", "核心词库", "应用内置日常·佛教·文法基础词条", "installed"),
    WordPackInfo("buddhist_dict", "佛教用语辞书", "离线释义与注记（可查词）", "installed"),
    WordPackInfo("jp_temples", "日本佛教寺庙大全", "各地名刹、堂塔名称（规划中）", "planned"),
    WordPackInfo("jp_masters", "日本高僧名字大全", "历代大师法名（规划中）", "planned"),
    WordPackInfo("sutras", "佛经名字大全", "经典异译标题（规划中）", "planned"),
    WordPackInfo("driving", "汽车驾驶相关日语", "免许·整备用语（规划中）", "planned"),
    WordPackInfo("jp_places", "日本地名大全", "都道府县及道场所在（规划中）", "planned"),
    WordPackInfo("jp_celebrities", "日本名人大全", "近现代公众人物（规划中）", "planned"),
    WordPackInfo("washoku", "日本料理名字大全", "料理·食材名称（规划中）", "planned"),
]