"""Built-in Buddhist Japanese dictionary (offline lookup, extended notes)."""

from __future__ import annotations

from typing import TypedDict


class DictEntry(TypedDict, total=False):
    term: str
    reading: str
    meaning_zh: str
    buddhist_note: str
    note_ja: str


# 与词库互补：强调查经、寺院语境的释义与注记。
BUDDHIST_DICTIONARY: list[DictEntry] = [
    {
        "term": "法華経",
        "reading": "ほっけきょう",
        "meaning_zh": "《法华经》",
        "buddhist_note": "天台宗根本经典；寺院勤行中常称「お法華経」。",
    },
    {
        "term": "法華玄義",
        "reading": "ほっけげんぎ",
        "meaning_zh": "智者大师所著《法华经》义疏，「天台三大部」之一",
        "buddhist_note": "智者智顗对《妙法莲华经》的义理诠释，凡十卷（或二十卷），阐发「五时八教」「一念三千」等天台核心教义。常与《法华文句》《摩诃止观》合称天台三大部，为天台宗必读典籍。",
        "note_ja": "智者智顗が『妙法蓮華経』の義理を解説した義疏。十巻（または二十巻）。「五時八教」「一念三千」など天台教学の核心を述べる。『法華文句』『摩訶止観』とともに天台三大部と称され、天台宗の必読典籍である。",
    },
    {
        "term": "法華文句",
        "reading": "ほっけもんく",
        "meaning_zh": "《法华经》注疏，天台三大部之一",
        "buddhist_note": "智者智顗对《法华经》逐句疏解之作，与《法华玄义》《摩诃止观》并称天台三大部。",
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


def find_dictionary_entry(kanji: str) -> DictEntry | None:
    from utils.text_normalize import normalize_term

    key = normalize_term(kanji)
    if not key:
        return None
    for row in BUDDHIST_DICTIONARY:
        if normalize_term(row["term"]) == key:
            return row
    return None