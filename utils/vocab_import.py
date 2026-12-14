"""Offline bulk vocabulary import: parse structured Chinese prompts into entries."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

KANA_RE = re.compile(r"^[\u3040-\u309F\u30A0-\u30FFー・\s]+$")

SECTION_HEADER_RE = re.compile(
    r"(日常(?:词库|用语)|佛教(?:词库|用语)|文法(?:词库|用语)?)\s*[：:]",
    flags=re.IGNORECASE,
)

IMPORT_INTENT_RE = re.compile(
    r"(存入.{0,6}词库|导入词库|批量.{0,4}词|添加到词库)",
    flags=re.IGNORECASE,
)


@dataclass
class VocabImportEntry:
    kanji: str
    reading: str
    meaning_zh: str
    example_ja: str
    category: str  # daily | buddhist | grammar


@dataclass
class VocabParseResult:
    entries: list[VocabImportEntry] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class VocabImportReport:
    added: int = 0
    updated: int = 0
    failed: int = 0
    error_lines: list[str] = field(default_factory=list)
    vocab_ids: list[int] = field(default_factory=list)


def is_kana_reading(text: str) -> bool:
    t = text.strip()
    if not t:
        return False
    return bool(KANA_RE.match(t))


def should_try_offline_import(text: str) -> bool:
    t = text.strip()
    if not t:
        return False
    if IMPORT_INTENT_RE.search(t):
        return True
    if SECTION_HEADER_RE.search(t):
        return True
    return False


def _category_from_header(header: str) -> str:
    if header.startswith("日常"):
        return "daily"
    if header.startswith("文法"):
        return "grammar"
    return "buddhist"


def _parse_item_chunk(chunk: str, category: str) -> tuple[Optional[VocabImportEntry], Optional[str]]:
    chunk = chunk.strip()
    if not chunk:
        return None, None
    chunk = re.sub(r"^[・\-\*]\s*", "", chunk)
    parts = [p.strip() for p in re.split(r"[、,，]", chunk) if p.strip()]
    if len(parts) < 2:
        return None, f"无法解析（需至少「词条、读音」）：{chunk[:60]}"

    kanji = parts[0]
    reading = parts[1]
    meaning_zh = ""
    example_ja = ""

    if len(parts) >= 3:
        meaning_zh = "，".join(parts[2:])

    if not is_kana_reading(reading):
        return None, f"读音无效（需假名）：{kanji} / {reading}"

    return (
        VocabImportEntry(
            kanji=kanji,
            reading=reading,
            meaning_zh=meaning_zh,
            example_ja=example_ja,
            category=category,
        ),
        None,
    )


def _split_section_body(body: str) -> list[str]:
    body = body.strip()
    if not body:
        return []
    chunks = re.split(r"[。；;]+|\n+", body)
    return [c.strip() for c in chunks if c.strip()]


def parse_vocab_bulk_text(text: str) -> VocabParseResult:
    """Parse text with 日常词库 / 佛教词库 sections."""
    result = VocabParseResult()
    t = text.strip()
    if not t:
        result.errors.append("内容为空")
        return result

    matches = list(SECTION_HEADER_RE.finditer(t))
    if not matches:
        result.errors.append("未找到「日常词库」或「佛教词库」分段标记")
        return result

    for i, m in enumerate(matches):
        header = m.group(1)
        category = _category_from_header(header)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(t)
        body = t[start:end]
        for chunk in _split_section_body(body):
            entry, err = _parse_item_chunk(chunk, category)
            if entry:
                result.entries.append(entry)
            elif err:
                result.errors.append(err)

    if not result.entries and not result.errors:
        result.errors.append("未解析到任何词条，请检查格式：词条、读音、释义。")

    return result


def format_import_report(report: VocabImportReport, parse_errors: list[str]) -> str:
    lines = [
        "【离线词库导入完成】",
        f"新增 {report.added} 条，覆盖更新 {report.updated} 条，失败 {report.failed} 条。",
    ]
    for e in parse_errors[:8]:
        lines.append(f"· 解析：{e}")
    for e in report.error_lines[:8]:
        lines.append(f"· 入库：{e}")
    extra = len(parse_errors) + len(report.error_lines) - 16
    if extra > 0:
        lines.append(f"（另有 {extra} 条提示未显示）")
    return "\n".join(lines)