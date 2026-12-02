"""Lightweight auto-tagging (rule-based, no model)."""

from __future__ import annotations

from database.constants import VALID_CATEGORIES

_TEMPLE_HINTS = ("寺", "院", "堂", "塔", "神社", "宮")
_MASTER_HINTS = ("大師", "上人", "法師", "和尚", "菩薩")
_SUTRA_HINTS = ("経", "論", "律", "半偈")
_PLACE_HINTS = ("山", "島", "都", "県", "市", "町", "村", "川")
_FOOD_HINTS = ("寿司", "刺身", "丼", "麺", "汁", "鍋", "焼")
_CAR_HINTS = ("車", "エンジン", "タイヤ", "免許", "運転", "ブレーキ")


def suggest_tags(
    kanji: str,
    reading: str,
    meaning_zh: str,
    category: str,
) -> list[str]:
    tags: list[str] = []
    k = kanji.strip()
    m = meaning_zh.strip()
    r = reading.strip()

    if category == "buddhist":
        tags.append("佛学术语")
    elif category == "grammar":
        tags.append("语法点")
        if len(k) <= 2 and k in "はがをにでとへより":
            tags.append("助词")

    if any(h in k for h in _TEMPLE_HINTS) or "寺" in m:
        tags.append("寺庙")
    if any(h in k for h in _MASTER_HINTS) or "大师" in m or "上人" in m:
        tags.append("人名")
    if any(h in k for h in _SUTRA_HINTS):
        tags.append("经典")
    if any(h in k for h in _PLACE_HINTS) or "位于" in m:
        tags.append("地名")
    if any(h in k for h in _FOOD_HINTS) or "料理" in m or "菜" in m:
        tags.append("料理")
    if any(h in k + m for h in _CAR_HINTS):
        tags.append("汽车零件")
    if "厨房" in m or "炊" in k:
        tags.append("厨房用品")
    if "学院" in k or "学科" in k:
        tags.append("学院用语")

    if r.endswith("する") or k.endswith("する") or "动词" in m:
        tags.append("动词")
    elif r.endswith("い") and len(k) <= 6:
        tags.append("形容词")
    elif r.endswith("な"):
        tags.append("形容词")
    elif category != "grammar" and k and not tags.count("动词"):
        tags.append("名词")

    deduped: list[str] = []
    for t in tags:
        if t not in deduped:
            deduped.append(t)
    return deduped