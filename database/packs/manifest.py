"""Word pack registry — download URLs filled when a Release zip exists."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class WordPackInfo:
    key: str
    name_zh: str
    description: str
    status: str  # bundled | planned | installed
    download_url: Optional[str] = None


WORD_PACKS: list[WordPackInfo] = [
    WordPackInfo("core", "核心词库", "应用内置日常·佛教·文法基础词条", "installed"),
    WordPackInfo("buddhist_dict", "佛教用语辞书", "离线释义与注记（可查词）", "installed"),
    WordPackInfo(
        "minna_shokyu_1",
        "大家的日语初级Ⅰ常用词",
        "初级Ⅰ第1–25课常用词（课次整理，安装后带读音模块）。",
        "planned",
        download_url="https://raw.githubusercontent.com/rongjiaqing888-code/japanese-practice-assistant/main/data/packs/minna_shokyu_1.zip",
    ),
    WordPackInfo(
        "jp_places_common",
        "日本常见地名",
        "日本人常识范围内的都道府县与知名地名（词包发布后可下载）。",
        "planned",
    ),
    WordPackInfo(
        "jp_names_common",
        "日本常见人名",
        "常见姓与名（词包发布后可下载）。",
        "planned",
    ),
    WordPackInfo(
        "jp_buddhist_terms",
        "日本佛教常用语",
        "常识范围内的佛教用语（词包发布后可下载）。",
        "planned",
    ),
]


def pack_by_key(key: str) -> Optional[WordPackInfo]:
    for p in WORD_PACKS:
        if p.key == key:
            return p
    return None
