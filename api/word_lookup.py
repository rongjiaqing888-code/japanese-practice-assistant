"""End-to-end dictionary lookup via web search, then persist to vocab."""

from __future__ import annotations

from typing import Any, Optional

import json

from api.groq_rewrite import GroqLookupError, fallback_rewrite, groq_configured, search_and_explain
from api.lookup_facts import gather_facts
from api.translate_free import ensure_chinese, is_mostly_latin, translate_text
from config.settings import AppSettings
from database.db import Database


def _default_modules(kind: str, data: dict[str, Any]) -> dict[str, bool]:
    loan = bool(data.get("is_loanword") or data.get("loanword_origin"))
    grammar = bool(data.get("grammar"))
    if kind == "grammar":
        return {
            "reading": True,
            "meaning": True,
            "loanword": False,
            "frequency": True,
            "scenes": True,
            "examples": True,
            "grammar": True,
        }
    if kind == "loanword" or loan:
        return {
            "reading": True,
            "meaning": True,
            "loanword": True,
            "frequency": True,
            "scenes": True,
            "examples": True,
            "grammar": False,
        }
    return {
        "reading": True,
        "meaning": True,
        "loanword": loan,
        "frequency": True,
        "scenes": True,
        "examples": True,
        "grammar": grammar,
    }


def _normalize_result(query: str, data: dict[str, Any], *, engine: str, error: str = "") -> dict[str, Any]:
    kind = str(data.get("kind") or "word").strip().lower()
    if kind not in {"word", "loanword", "grammar", "chinese"}:
        if data.get("grammar"):
            kind = "grammar"
        elif data.get("is_loanword") or data.get("loanword_origin"):
            kind = "loanword"
        elif data.get("translated_from_zh"):
            kind = "chinese"
        else:
            kind = "word"
    modules = data.get("modules") if isinstance(data.get("modules"), dict) else {}
    defaults = _default_modules(kind, data)
    merged = {k: bool(modules[k]) if k in modules else defaults[k] for k in defaults}
    if kind == "loanword":
        merged["loanword"] = True
    if kind == "grammar":
        merged["grammar"] = True
        merged["loanword"] = False
    if not (data.get("loanword_origin") or "").strip():
        merged["loanword"] = False
    if not data.get("grammar"):
        merged["grammar"] = False
    try:
        freq = int(data.get("freq_percent") or 0)
    except (TypeError, ValueError):
        freq = 0
    if freq <= 0:
        merged["frequency"] = False
        freq = 0
    examples = []
    for ex in data.get("examples") or []:
        ja = (ex.get("ja") or "").strip()
        if not ja:
            continue
        zh = (ex.get("zh") or "").strip()
        zh = _example_zh(ja, zh)
        examples.append(
            {
                "ja": ja,
                "zh": zh,
                "source": (ex.get("source") or "").strip(),
            }
        )
    if not examples:
        merged["examples"] = False
    if not (data.get("meaning_zh") or "").strip():
        merged["meaning"] = False
    if not (data.get("reading") or "").strip() and kind != "grammar":
        merged["reading"] = bool(data.get("headword"))
    data["kind"] = kind
    data["modules"] = merged
    data["examples"] = examples
    data["freq_percent"] = freq
    data["ok"] = True
    data["engine"] = engine
    data["query"] = query
    data["headword"] = (data.get("headword") or query).strip()
    data["reading"] = (data.get("reading") or "").strip()
    if error and engine == "fallback":
        data["engine_note"] = f"全网检索不可用：{error[:160]}"
    try:
        from api.pitch import attach_pitch

        attach_pitch(data)
    except Exception:
        modules = data.get("modules") if isinstance(data.get("modules"), dict) else {}
        modules["audio"] = True
        data["modules"] = modules
    return data


def _example_zh(ja: str, zh: str) -> str:
    text = zh.strip()
    if text and not is_mostly_latin(text) and any("\u4e00" <= c <= "\u9fff" for c in text):
        return text
    if ja:
        tr = translate_text(ja, "ja", "zh-CN")
        if tr:
            return tr
    if text:
        return ensure_chinese(text, source_hint="en") or text
    return ""


def lookup_word(
    query: str,
    db: Optional[Database] = None,
    settings: Optional[AppSettings] = None,
    *,
    force: bool = False,
) -> dict[str, Any]:
    q = query.strip()
    if not q:
        return {"ok": False, "error": "请输入要查的词"}
    if db is not None and not force:
        hit = db.find_memory_lookup(q)
        if hit:
            _vocab, data = hit
            data["from_memory"] = True
            engine = str(data.get("engine") or "memory")
            return _normalize_result(q, data, engine=engine)
    error = ""
    if settings is not None and groq_configured(settings):
        try:
            raw = search_and_explain(q, settings)
            return _normalize_result(q, raw, engine="groq")
        except GroqLookupError as e:
            error = str(e)
    facts = gather_facts(q, db=db)
    raw = fallback_rewrite(facts.to_prompt_dict())
    return _normalize_result(q, raw, engine="fallback", error=error)


def save_lookup_to_vocab(db: Database, data: dict[str, Any]) -> Optional[int]:
    if not data.get("ok"):
        return None
    kanji = (data.get("headword") or data.get("query") or "").strip()
    if not kanji:
        return None
    reading = (data.get("reading") or kanji).strip()
    meaning = (data.get("meaning_zh") or "").strip()[:400]
    examples = data.get("examples") or []
    example_ja = examples[0]["ja"] if examples else ""
    kind = data.get("kind")
    if kind == "grammar":
        category = "grammar"
    elif any("佛教" in str(s.get("label", "")) or s.get("emoji") == "🛕" for s in data.get("scenes") or []):
        category = "buddhist"
    else:
        category = "daily"
    existing = db.find_vocabulary_id_by_kanji(kanji)
    if existing:
        db.update_vocabulary(existing, kanji, reading, meaning, example_ja, category)
        vid = existing
    else:
        vid = db.add_vocabulary(kanji, reading, meaning, example_ja, category)
    detail_zh = meaning
    if examples:
        detail_zh += "\n\n" + "\n".join(
            f"{ex.get('ja','')}（{ex.get('zh','')}）〔{ex.get('source','')}〕" for ex in examples
        )
    detail_ja = "\n".join(ex.get("ja", "") for ex in examples)
    payload = dict(data)
    payload["from_memory"] = True
    db.update_vocabulary_enrichment(
        vid,
        detail_zh=detail_zh,
        detail_ja=detail_ja,
        reading=reading,
        meaning_zh=meaning,
        example_ja=example_ja,
        lookup_json=json.dumps(payload, ensure_ascii=False),
    )
    return vid


def lookup_as_vocab_fields(data: dict[str, Any]) -> dict[str, str]:
    kanji = (data.get("headword") or data.get("query") or "").strip()
    reading = (data.get("reading") or kanji).strip()
    meaning = (data.get("meaning_zh") or "").strip()[:400]
    examples = data.get("examples") or []
    example_ja = examples[0]["ja"] if examples else ""
    detail_zh = meaning
    if examples:
        detail_zh += "\n\n" + "\n".join(
            f"{ex.get('ja','')}（{ex.get('zh','')}）〔{ex.get('source','')}〕" for ex in examples
        )
    detail_ja = "\n".join(ex.get("ja", "") for ex in examples)
    payload = dict(data)
    payload["from_memory"] = True
    return {
        "kanji": kanji,
        "reading": reading,
        "meaning_zh": meaning,
        "example_ja": example_ja,
        "detail_zh": detail_zh,
        "detail_ja": detail_ja,
        "lookup_json": json.dumps(payload, ensure_ascii=False),
    }
