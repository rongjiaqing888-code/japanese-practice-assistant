"""Merge free dictionary sources into vocabulary enrichment payload."""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from api.dict_jisho import lookup_jisho_exact
from api.dict_tenkai import lookup_tenkai
from api.dict_yori import lookup_yori
from api.translate_free import ensure_chinese, ensure_japanese, translate_text
from api.wiki_summary import wiki_extract_relevant
from database.buddhist_dictionary import find_dictionary_entry
from database.db import Database
from utils.term_extract import extract_inline_terms
from utils.text_normalize import lookup_variants

CACHE_TTL_SEC = 7 * 24 * 3600
CACHE_VERSION = "v4"
REQUEST_GAP = 0.35
_last_request_at = 0.0


def _throttle() -> None:
    global _last_request_at
    now = time.time()
    wait = REQUEST_GAP - (now - _last_request_at)
    if wait > 0:
        time.sleep(wait)
    _last_request_at = time.time()


@dataclass
class EnrichResult:
    kanji: str
    reading: str = ""
    meaning_zh: str = ""
    detail_zh: str = ""
    detail_ja: str = ""
    example_ja: str = ""
    inline_terms: list[dict[str, str]] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def _parse_yori_payload(data: Any, fallback_q: str) -> tuple[str, str, str, str]:
    if not data or not isinstance(data, dict):
        return fallback_q, "", "", ""
    w = data.get("headword") or fallback_q
    r = ""
    for hw in data.get("headwords") or []:
        if hw.get("reading"):
            r = hw["reading"]
            break
    glosses: list[str] = []
    for sense in data.get("senses") or []:
        for g in sense.get("glosses") or []:
            t = g.get("text") if isinstance(g, dict) else g
            if t and str(t) not in glosses:
                glosses.append(str(t))
    m = glosses[0] if glosses else ""
    detail = "；".join(glosses[:8]) if glosses else m
    return w, r, m, detail


def _has_kana(text: str) -> bool:
    return any(0x3040 <= ord(c) <= 0x30FF for c in text)


def _from_tenkai(data: dict[str, Any]) -> tuple[str, str, str, str]:
    reading = data.get("reading") or ""
    defs = data.get("definitions") or []
    zh_parts: list[str] = []
    ja_parts: list[str] = []
    for d in defs:
        text = (d.get("text") or "").strip()
        lang = (d.get("lang") or "").lower()
        if not text:
            continue
        if lang in ("zh", "zh-cn", "zh-tw"):
            zh_parts.append(text)
        elif _has_kana(text) or lang in ("ja", "jpn"):
            ja_parts.append(text)
        elif any("\u4e00" <= c <= "\u9fff" for c in text):
            zh_parts.append(text)
    meaning = zh_parts[0] if zh_parts else ""
    return (
        reading,
        meaning,
        "；".join(zh_parts[:4]) if zh_parts else "",
        "；".join(ja_parts[:4]) if ja_parts else "",
    )


def _from_jisho_entry(entry: dict[str, Any]) -> tuple[str, str, str]:
    jap = entry.get("japanese") or [{}]
    reading = jap[0].get("reading") if jap else ""
    word = jap[0].get("word") if jap else ""
    senses = entry.get("senses") or []
    en_defs: list[str] = []
    for s in senses[:4]:
        for d in s.get("english_definitions") or []:
            if d and d not in en_defs:
                en_defs.append(str(d))
    meaning = "；".join(en_defs[:4]) if en_defs else ""
    return word or "", reading or "", meaning


def _cache_is_usable(hit: EnrichResult, kanji: str) -> bool:
    if hit.detail_zh.strip() or hit.detail_ja.strip():
        return True
    if len(kanji) <= 2:
        return bool(hit.meaning_zh.strip())
    return False


def _append_block(existing: str, title: str, body: str) -> str:
    body = body.strip()
    if not body:
        return existing.strip()
    block = f"【{title}】\n{body}"
    if not existing.strip():
        return block
    if body in existing:
        return existing.strip()
    return f"{existing.strip()}\n\n{block}"


def _first_zh_sentence(text: str, *, max_len: int = 120) -> str:
    s = text.strip()
    if not s:
        return ""
    part = re.split(r"[。．\n]", s, maxsplit=1)[0].strip()
    if len(part) > max_len:
        part = part[: max_len - 1] + "…"
    return part


def _apply_wiki_bilingual(
    result: EnrichResult,
    sources: list[str],
    kanji: str,
    reading: str,
) -> None:
    _throttle()
    wiki_ja = wiki_extract_relevant("ja", kanji, reading)
    if wiki_ja:
        sources.append("维基百科(ja)")
        result.detail_ja = _append_block(result.detail_ja, "维基百科", wiki_ja)

    _throttle()
    wiki_zh = wiki_extract_relevant("zh", kanji, reading)
    if wiki_zh:
        sources.append("维基百科(zh)")
        result.detail_zh = _append_block(result.detail_zh, "维基百科", wiki_zh)
        if not result.meaning_zh:
            result.meaning_zh = _first_zh_sentence(wiki_zh)

    if "【维基百科】" not in result.detail_ja and wiki_zh:
        ja_from_zh = ensure_japanese(wiki_zh, source_hint="zh")
        if ja_from_zh and ja_from_zh != wiki_zh:
            sources.append("译文(ja)")
            result.detail_ja = _append_block(result.detail_ja, "维基百科", ja_from_zh)


def enrich_vocabulary(
    db: Database,
    kanji: str,
    reading: str = "",
    *,
    use_cache: bool = True,
) -> EnrichResult:
    k = kanji.strip()
    r = reading.strip()
    cache_key = f"{CACHE_VERSION}|{k}|{r}"

    if use_cache:
        cached = db.get_lookup_cache(cache_key)
        if cached:
            data = json.loads(cached)
            hit = EnrichResult(**data)
            if _cache_is_usable(hit, k):
                return hit

    result = EnrichResult(kanji=k, reading=r)
    sources: list[str] = []
    variants = lookup_variants(k, r)

    local = find_dictionary_entry(k)
    if not local:
        hits = db.lookup_buddhist_dictionary(k, limit=5)
        for hit in hits:
            from utils.text_normalize import term_matches

            if term_matches(hit.get("term", ""), k):
                local = hit  # type: ignore[assignment]
                break

    if local:
        result.reading = result.reading or local.get("reading", "")
        result.meaning_zh = local.get("meaning_zh", "")
        note = local.get("buddhist_note", "") or result.meaning_zh
        result.detail_zh = _append_block(result.detail_zh, "佛教辞书", note)
        note_ja = local.get("note_ja") or ensure_japanese(note, source_hint="zh")
        if note_ja:
            result.detail_ja = _append_block(result.detail_ja, "佛教辞书", note_ja)
        sources.append("本地佛教辞书")

    jisho_entries: list[dict[str, Any]] = []
    for q in variants:
        _throttle()
        yori = lookup_yori(q)
        if yori:
            sources.append("Yori Dict")
            _yw, yr, ym, yd = _parse_yori_payload(yori, k)
            result.reading = result.reading or yr
            if ym:
                if not result.meaning_zh:
                    result.meaning_zh = ym[:200]
                result.detail_zh = _append_block(result.detail_zh, "词典释义", yd or ym)
            break

    for q in variants:
        _throttle()
        tenkai = lookup_tenkai(q)
        if tenkai:
            sources.append("Tenkai")
            tr, tm, td_zh, td_ja = _from_tenkai(tenkai)
            result.reading = result.reading or tr
            if tm and not result.meaning_zh:
                result.meaning_zh = tm
            if td_zh:
                result.detail_zh = _append_block(result.detail_zh, "Tenkai", td_zh)
            if td_ja:
                result.detail_ja = _append_block(result.detail_ja, "Tenkai", td_ja)
            break

    for q in variants:
        entry = lookup_jisho_exact(q, r)
        if entry:
            sources.append("Jisho")
            jisho_entries = [entry]
            _jw, jr, jm = _from_jisho_entry(entry)
            result.reading = result.reading or jr
            if jm:
                zh_ref = translate_text(jm, "en", "zh-CN")
                if zh_ref and not result.meaning_zh:
                    result.meaning_zh = zh_ref[:200]
                if zh_ref:
                    result.detail_zh = _append_block(
                        result.detail_zh, "英和参考", zh_ref[:400]
                    )
            break

    _apply_wiki_bilingual(result, sources, k, r)

    if not result.detail_zh.strip() and result.meaning_zh:
        result.detail_zh = _append_block("", "概要", result.meaning_zh)

    combined_for_terms = f"{result.detail_ja}\n{result.detail_zh}"
    result.inline_terms = extract_inline_terms(combined_for_terms, jisho_entries)
    if not result.inline_terms:
        result.inline_terms = extract_inline_terms(combined_for_terms, [])

    result.sources = sources
    db.set_lookup_cache(cache_key, result.to_json(), ttl_sec=CACHE_TTL_SEC)
    return result