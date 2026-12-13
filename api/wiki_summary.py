"""Wikipedia REST summaries (zh / ja) with relevance-aware search."""

from __future__ import annotations

import re
from typing import Optional
from urllib.parse import quote

import requests

from utils.text_normalize import lookup_variants, normalize_term

TIMEOUT = 15
HEADERS = {"User-Agent": "JapanesePracticeAssistant/1.0 (desktop dict; educational)"}

_WIKI_BAD_FOR_TEXT = re.compile(
    r"尖閣|诸岛|諸島|年表|钓鱼岛|釣魚島|disambiguation|may refer to",
    re.IGNORECASE,
)


def _wiki_lang_url(lang: str, title: str) -> str:
    t = quote(title.replace(" ", "_"), safe="")
    return f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{t}"


def wiki_summary(lang: str, title: str) -> Optional[str]:
    title = title.strip()
    if not title:
        return None
    try:
        r = requests.get(_wiki_lang_url(lang, title), headers=HEADERS, timeout=TIMEOUT)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        data = r.json()
        extract = data.get("extract") or ""
        return extract.strip() or None
    except (requests.RequestException, ValueError):
        return None


def wiki_search_titles(lang: str, query: str, *, limit: int = 8) -> list[str]:
    q = query.strip()
    if not q:
        return []
    try:
        r = requests.get(
            f"https://{lang}.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": q,
                "format": "json",
                "utf8": 1,
                "srlimit": limit,
            },
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        hits = r.json().get("query", {}).get("search", [])
        return [str(h.get("title", "")) for h in hits if h.get("title")]
    except (requests.RequestException, ValueError):
        return []


def _title_score(title: str, variants: list[str]) -> int:
    t = normalize_term(title)
    best = 0
    for raw in variants:
        q = normalize_term(raw)
        if not q:
            continue
        if t == q:
            best = max(best, 100)
        elif q in t:
            best = max(best, 85)
        elif t in q:
            best = max(best, 75)
        elif len(q) >= 2 and q[:2] in t:
            best = max(best, 40)
    return best


def _extract_score(extract: str, variants: list[str]) -> int:
    if not extract:
        return 0
    if _WIKI_BAD_FOR_TEXT.search(extract):
        return 0
    best = 0
    for raw in variants:
        if not raw:
            continue
        n = normalize_term(raw)
        if f"《{n}》" in extract or f"《{raw}》" in extract:
            best = max(best, 88)
        if n in extract or raw in extract:
            best = max(best, 72)
    return best


def _pick_sentences_about(extract: str, variants: list[str], *, max_len: int = 1200) -> str:
    if not extract:
        return ""
    if not any(normalize_term(v) in normalize_term(extract) or v in extract for v in variants if v):
        return extract[:max_len]
    parts = re.split(r"(?<=[。．！？\n])", extract)
    picked: list[str] = []
    length = 0
    for sent in parts:
        if not sent.strip():
            continue
        if any(v and (v in sent or normalize_term(v) in normalize_term(sent)) for v in variants):
            picked.append(sent)
            length += len(sent)
        elif picked and length < 200:
            picked.append(sent)
            length += len(sent)
        if length >= max_len:
            break
    text = "".join(picked).strip()
    return text[:max_len] if text else extract[:max_len]


def wiki_find_best(lang: str, kanji: str, reading: str = "") -> Optional[str]:
    variants = lookup_variants(kanji, reading)
    if not variants:
        return None

    candidates: list[tuple[int, str, str]] = []

    for q in variants:
        for title in wiki_search_titles(lang, q):
            ts = _title_score(title, variants)
            extract = wiki_summary(lang, title)
            if not extract or len(extract) < 20:
                continue
            es = _extract_score(extract, variants)
            score = max(ts, es)
            if score < 55:
                continue
            if _WIKI_BAD_FOR_TEXT.search(title):
                continue
            focused = _pick_sentences_about(extract, variants)
            candidates.append((score, title, focused))

        direct = wiki_summary(lang, q)
        if direct and len(direct) > 25:
            es = _extract_score(direct, variants)
            ts = _title_score(q, variants)
            score = max(ts, es, 80 if ts == 100 else 0)
            if score >= 55 and not _WIKI_BAD_FOR_TEXT.search(direct):
                candidates.append((score, q, _pick_sentences_about(direct, variants)))

        for extra_q in (f'"{q}"', f"{q} 天台", f"{q} 智者"):
            if extra_q == q:
                continue
            for title in wiki_search_titles(lang, extra_q, limit=5):
                extract = wiki_summary(lang, title)
                if not extract:
                    continue
                es = _extract_score(extract, variants)
                if es < 65:
                    continue
                candidates.append((es, title, _pick_sentences_about(extract, variants)))

    if not candidates:
        for title in _fallback_titles(variants):
            extract = wiki_summary(lang, title)
            if not extract:
                continue
            es = _extract_score(extract, variants)
            if es < 65:
                continue
            focused = _pick_sentences_about(extract, variants)
            if focused:
                return focused
        return None
    candidates.sort(key=lambda x: (-x[0], -len(x[2])))
    return candidates[0][2]


def _fallback_titles(variants: list[str]) -> list[str]:
    keys = {normalize_term(v) for v in variants if v}
    titles: list[str] = []
    if any("玄義" in k or "玄义" in k for k in keys):
        titles.extend(["智顗", "智顗 (天台宗)"])
    if any("文句" in k for k in keys):
        titles.append("智顗")
    if any("止観" in k or "止观" in k for k in keys):
        titles.extend(["天台宗", "智顗"])
    out: list[str] = []
    for t in titles:
        if t not in out:
            out.append(t)
    return out


def wiki_search_summary(lang: str, query: str) -> Optional[str]:
    return wiki_find_best(lang, query, "")


def wiki_best_summary(lang: str, kanji: str, reading: str = "") -> Optional[str]:
    return wiki_find_best(lang, kanji, reading)


def wiki_extract_relevant(lang: str, kanji: str, reading: str = "") -> Optional[str]:
    """Return wiki text only when it actually discusses the query term."""
    variants = lookup_variants(kanji, reading)
    text = wiki_find_best(lang, kanji, reading)
    if not text:
        return None
    if _extract_score(text, variants) >= 65:
        return text
    return None