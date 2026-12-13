"""Collect attested facts for a lookup query (no generative rewriting)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import requests

from api.dict_jisho import lookup_jisho, lookup_jisho_exact
from api.dict_tenkai import lookup_tenkai
from api.dict_yori import lookup_yori
from api.query_detect import detect_query_lang, has_kana
from database.buddhist_dictionary import BUDDHIST_DICTIONARY, find_dictionary_entry
from utils.text_normalize import lookup_variants, normalize_term, to_traditional

TIMEOUT = 8
HEADERS = {"User-Agent": "JapanesePracticeAssistant/2.0 (lookup; educational)"}
ROOT = Path(__file__).resolve().parents[1]


def _load_json(name: str) -> Any:
    path = ROOT / "data" / name
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


GRAMMAR_PACK: list[dict[str, Any]] = _load_json("grammar_pack.json")
EXAMPLE_PACK: list[dict[str, Any]] = _load_json("example_pack.json")


@dataclass
class LookupFacts:
    query: str
    lang: str
    headword: str = ""
    reading: str = ""
    glosses_zh: list[str] = field(default_factory=list)
    glosses_en: list[str] = field(default_factory=list)
    loan_origin: str = ""
    pos: list[str] = field(default_factory=list)
    jlpt: list[str] = field(default_factory=list)
    is_common: bool = False
    freq_tags: list[str] = field(default_factory=list)
    freq_percent: Optional[int] = None
    freq_note: str = ""
    examples: list[dict[str, str]] = field(default_factory=list)
    grammar: Optional[dict[str, Any]] = None
    buddhist_note: str = ""
    sources: list[str] = field(default_factory=list)
    translated_from_zh: bool = False

    def to_prompt_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "lang": self.lang,
            "headword": self.headword,
            "reading": self.reading,
            "glosses_zh": self.glosses_zh[:8],
            "glosses_en": self.glosses_en[:6],
            "loan_origin": self.loan_origin,
            "pos": self.pos[:8],
            "jlpt": self.jlpt,
            "is_common": self.is_common,
            "freq_tags": self.freq_tags,
            "freq_percent": self.freq_percent,
            "freq_note": self.freq_note,
            "examples": self.examples[:5],
            "grammar": self.grammar,
            "buddhist_note": self.buddhist_note[:500],
            "translated_from_zh": self.translated_from_zh,
        }


def match_grammar(query: str) -> Optional[dict[str, Any]]:
    q = query.strip()
    nq = normalize_term(q)
    for item in GRAMMAR_PACK:
        keys = item.get("keys") or []
        if q in keys or nq in keys:
            return item
        if any(k in q and len(k) >= 2 for k in keys):
            return item
    return None


def _local_examples(term: str) -> list[dict[str, str]]:
    n = normalize_term(term)
    out: list[dict[str, str]] = []
    for row in EXAMPLE_PACK:
        if normalize_term(row.get("term", "")) == n or row.get("term") == term:
            out.append(
                {
                    "ja": row["ja"],
                    "zh": row.get("zh", ""),
                    "source": row.get("source", ""),
                    "kind": row.get("kind", ""),
                }
            )
    return out


def _tatoeba_examples(term: str) -> list[dict[str, str]]:
    q = term.strip()
    if not q or len(q) > 40:
        return []
    try:
        r = requests.get(
            "https://tatoeba.org/en/api_v0/search",
            params={"from": "jpn", "to": "eng", "query": q, "orphans": "no", "unapproved": "no"},
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        if r.status_code != 200:
            return []
        results = r.json().get("results") or []
        out: list[dict[str, str]] = []
        for item in results[:6]:
            text = (item.get("text") or "").strip()
            if not text:
                continue
            trans = ""
            for t in item.get("translations") or []:
                if isinstance(t, list):
                    for inner in t:
                        if inner.get("lang") in ("eng", "cmn", "wuu"):
                            trans = inner.get("text") or trans
                elif isinstance(t, dict) and t.get("text"):
                    trans = t.get("text")
                if trans:
                    break
            sid = item.get("id")
            out.append(
                {
                    "ja": text,
                    "zh": trans,
                    "source": f"Tatoeba #{sid}" if sid else "Tatoeba",
                    "kind": "tatoeba",
                }
            )
        return out
    except (requests.RequestException, ValueError, TypeError):
        return []


def _nf_to_percent(tags: list[str], jlpt: list[str], is_common: bool) -> tuple[Optional[int], str]:
    nf = None
    for t in tags:
        if t.startswith("nf") and t[2:].isdigit():
            nf = int(t[2:])
            break
    if nf is not None:
        pct = max(8, min(98, int(round(100 - (nf - 1) * 2.0))))
        return pct, f"JMdict 新闻词频档 nf{nf:02d}（每档约 500 词）换算，非实时语料百分比"
    if any("n5" in x.lower() for x in jlpt):
        return 88, "公开 JLPT N5 词汇表推断为高频入门词"
    if any("n4" in x.lower() for x in jlpt):
        return 72, "公开 JLPT N4 词汇表"
    if any("n3" in x.lower() for x in jlpt):
        return 55, "公开 JLPT N3 词汇表"
    if any("n2" in x.lower() for x in jlpt):
        return 38, "公开 JLPT N2 词汇表"
    if any("n1" in x.lower() for x in jlpt):
        return 24, "公开 JLPT N1 词汇表"
    if is_common or "news1" in tags or "ichi1" in tags or "gai1" in tags:
        return 70, "JMdict 常用标记（P／news1／ichi1／gai1）"
    return None, "语料未给出可靠词频，圆环显示为未知"


def _parse_yori(data: dict[str, Any]) -> dict[str, Any]:
    head = data.get("headword") or ""
    reading = ""
    tags: list[str] = []
    for hw in data.get("headwords") or []:
        if hw.get("reading") and not reading:
            reading = hw["reading"]
        for t in hw.get("tags") or []:
            if t not in tags:
                tags.append(str(t))
        if hw.get("common"):
            tags.append("common")
    glosses: list[str] = []
    pos: list[str] = []
    for sense in data.get("senses") or []:
        for p in sense.get("partOfSpeech") or []:
            if p not in pos:
                pos.append(str(p))
        for g in sense.get("glosses") or []:
            t = g.get("text") if isinstance(g, dict) else g
            if t and str(t) not in glosses:
                glosses.append(str(t))
    return {"head": head, "reading": reading, "glosses": glosses, "pos": pos, "tags": tags}


def _jisho_loan_origin(entry: dict[str, Any]) -> str:
    for sense in entry.get("senses") or []:
        for src in sense.get("source") or []:
            if isinstance(src, dict):
                lang = src.get("language") or ""
                word = src.get("word") or src.get("text") or ""
                if word:
                    return f"{word}" + (f" ({lang})" if lang else "")
            elif isinstance(src, str) and src.strip():
                return src.strip()
        info = " ".join(sense.get("info") or [])
        if "From " in info:
            return info
        tags = [str(t).lower() for t in sense.get("tags") or []]
        if any("gairaigo" in t or "wasei" in t for t in tags):
            eng = (sense.get("english_definitions") or [None])[0]
            if eng:
                return str(eng)
    return ""


def _collect_examples(term: str, reading: str) -> list[dict[str, str]]:
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for pool in (
        _local_examples(term),
        _local_examples(reading) if reading else [],
        _tatoeba_examples(term),
    ):
        for ex in pool:
            ja = ex.get("ja", "").strip()
            if not ja or ja in seen:
                continue
            seen.add(ja)
            out.append(ex)
            if len(out) >= 5:
                return out
    return out


def gather_facts(query: str, db: Any = None) -> LookupFacts:
    q = query.strip()
    lang = detect_query_lang(q)
    facts = LookupFacts(query=q, lang=lang)
    grammar = match_grammar(q)
    if grammar:
        facts.grammar = grammar
        facts.headword = grammar.get("title") or q
        facts.sources.append("本地语法表")

    variants = lookup_variants(q, "")
    if lang == "cjk" and q not in variants:
        variants.append(to_traditional(q))

    yori = None
    for v in variants:
        yori = lookup_yori(v)
        if yori:
            break
    skip_lexicon = bool(grammar)
    if yori and not skip_lexicon:
        parsed = _parse_yori(yori)
        facts.headword = facts.headword or parsed["head"] or q
        facts.reading = parsed["reading"]
        facts.glosses_zh = parsed["glosses"]
        facts.pos.extend(parsed["pos"])
        facts.freq_tags.extend(parsed["tags"])
        facts.sources.append("Yori/JMdict")

    jisho_entry = None
    if not skip_lexicon:
        for v in variants:
            jisho_entry = lookup_jisho_exact(v, facts.reading)
            if jisho_entry:
                break
        if not jisho_entry:
            hits = lookup_jisho(variants[0] if variants else q)
            if hits:
                jisho_entry = hits[0]
    if jisho_entry:
        jap = jisho_entry.get("japanese") or [{}]
        facts.headword = facts.headword or jap[0].get("word") or q
        facts.reading = facts.reading or jap[0].get("reading") or ""
        facts.jlpt = list(jisho_entry.get("jlpt") or [])
        facts.is_common = bool(jisho_entry.get("is_common"))
        for sense in jisho_entry.get("senses") or []:
            facts.glosses_en.extend(sense.get("english_definitions") or [])
            facts.pos.extend(sense.get("parts_of_speech") or [])
            facts.freq_tags.extend(str(t) for t in (sense.get("tags") or []))
        facts.loan_origin = _jisho_loan_origin(jisho_entry)
        facts.sources.append("Jisho")

    tenkai = None if skip_lexicon else lookup_tenkai(facts.headword or q)
    if tenkai:
        for d in tenkai.get("definitions") or []:
            text = (d.get("text") or "").strip()
            lang_d = (d.get("lang") or "").lower()
            if not text:
                continue
            if lang_d.startswith("zh") or (not has_kana(text) and any("\u4e00" <= c <= "\u9fff" for c in text)):
                if text not in facts.glosses_zh:
                    facts.glosses_zh.append(text)
            elif has_kana(text) and not facts.reading:
                facts.reading = tenkai.get("reading") or facts.reading
        facts.reading = facts.reading or tenkai.get("reading") or ""
        facts.sources.append("Tenkai")

    bud = find_dictionary_entry(facts.headword or q) or find_dictionary_entry(q)
    if bud:
        facts.buddhist_note = bud.get("buddhist_note") or ""
        if bud.get("meaning_zh") and bud["meaning_zh"] not in facts.glosses_zh:
            facts.glosses_zh.insert(0, bud["meaning_zh"])
        facts.reading = facts.reading or bud.get("reading") or ""
        facts.headword = facts.headword or bud.get("term") or q
        facts.sources.append("本地佛教辞书")
    elif db is not None:
        try:
            rows = db.lookup_buddhist_dictionary(q, limit=3)
            for row in rows:
                if normalize_term(row.get("term", "")) == normalize_term(q):
                    facts.buddhist_note = row.get("buddhist_note") or ""
                    facts.sources.append("本地佛教辞书")
                    break
        except Exception:
            pass

    if lang == "cjk" and facts.headword and facts.headword != q and facts.glosses_zh:
        facts.translated_from_zh = True

    facts.headword = facts.headword or q
    facts.examples = _collect_examples(facts.headword, facts.reading)
    if facts.examples:
        facts.sources.append("例句语料")

    uniq_pos: list[str] = []
    for p in facts.pos:
        if p and p not in uniq_pos:
            uniq_pos.append(p)
    facts.pos = uniq_pos

    pct, note = _nf_to_percent(facts.freq_tags, facts.jlpt, facts.is_common)
    facts.freq_percent = pct
    facts.freq_note = note
    return facts
