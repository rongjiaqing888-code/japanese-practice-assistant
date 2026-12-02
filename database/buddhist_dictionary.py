"""Built-in Buddhist Japanese dictionary (offline lookup, extended notes)."""

from __future__ import annotations

from typing import TypedDict


class DictEntry(TypedDict):
    term: str
    reading: str
    meaning_zh: str
    buddhist_note: str


# 与词库互补：强调查经、寺院语境的释义与注记。
BUDDHIST_DICTIONARY: list[DictEntry] = [
    {
        "term": "法華経",
        "reading": "ほっけきょう",
        "meaning_zh": "《法华经》",
        "buddhist_note": "天台宗根本经典；寺院勤行中常称「お法華経」。",
    },
    {
        "term": "止観",
        "reading": "しかん",
        "meaning_zh": "止观（奢摩他·毗婆舍那）",
        "buddhist_note": "天台教学核心：止心息乱，观一切法实相。",
    },
    {
        "term": "三昧",
        "reading": "ざんまい",
        "meaning_zh": "三昧、定境",
        "buddhist_note": "汉译「三昧」；法華三昧、常行·常坐三昧为天台特重。",
    },
    {
        "term": "入定",
        "reading": "にゅうじょう",
        "meaning_zh": "进入禅定",
        "buddhist_note": "修行中表示心识安住于禅境，与「起定」相对。",
    },
    {
        "term": "堂入り",
        "reading": "どういり",
        "meaning_zh": "入堂修行",
        "buddhist_note": "比叡山等僧院用语：正式入殿参加行道或精进修行。",
    },
    {
        "term": "籠山",
        "reading": "ろうざん",
        "meaning_zh": "笼山（山居修行）",
        "buddhist_note": "隐喻闭门本山修行，少与俗尘接触。",
    },
    {
        "term": "四教",
        "reading": "しきょう",
        "meaning_zh": "天台四教",
        "buddhist_note": "藏、通、别、圆——判释一切佛语的教相。",
    },
    {
        "term": "円教",
        "reading": "えんきょう",
        "meaning_zh": "圆教",
        "buddhist_note": "最究竟教相；天台以《法华》为圆教究竟。",
    },
    {
        "term": "菩薩",
        "reading": "ぼさつ",
        "meaning_zh": "菩萨",
        "buddhist_note": "寺院文中多读「ぼさつ」；行者回向之处。",
    },
    {
        "term": "般若",
        "reading": "はんにゃ",
        "meaning_zh": "般若、智慧",
        "buddhist_note": "《般若心经》勤行中「はんにゃ」を相续持诵。",
    },
    {
        "term": "参禅",
        "reading": "さんぜん",
        "meaning_zh": "参禅",
        "buddhist_note": "参究禅法；天台亦重止观参究，与单纯坐禅体系略有不同。",
    },
    {
        "term": "延暦寺",
        "reading": "えんりゃくじ",
        "meaning_zh": "延历寺",
        "buddhist_note": "天台宗总本山，比叡山核心道场。",
    },
    {
        "term": "根本大師",
        "reading": "こんぽんだいし",
        "meaning_zh": "根本大师（最澄尊号）",
        "buddhist_note": "开山圣德；学天台必礼拜先德。",
    },
    {
        "term": "一行三昧",
        "reading": "いちぎょうざんまい",
        "meaning_zh": "一行三昧",
        "buddhist_note": "依《法华》之一心精进三昧行法。",
    },
    {
        "term": "無言",
        "reading": "むごん",
        "meaning_zh": "无言、默传",
        "buddhist_note": "教外别传之意；亦指少语用功。",
    },
]