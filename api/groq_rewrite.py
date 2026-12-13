"""Web-search lookup with Groq openai/gpt-oss-120b + browser_search."""

from __future__ import annotations

import json
import re
from typing import Any

import requests

from config.settings import AppSettings

DEFAULT_GROQ_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"

SYSTEM = """你是日语电子词典编辑。必须先用 browser_search 全网检索该词（日语词典、维基、Tatoeba、语法站点、新闻），再根据检索结果用中文写讲解。
不要依赖用户本地辞书。不要编造没有检索到的出处。

先判断词性 kind，只能是：
word = 普通日语词（含汉字词、和语、专名）
loanword = 外来语（片假名且来自外语）
grammar = 语法、助词、活用、句型
chinese = 用户输入中文，需先给出对应日语词再讲解

按 kind 决定 modules 哪些为 true：
- 所有 kind：reading, meaning, examples, frequency, scenes 一般为 true
- loanword：loanword 必须 true
- grammar：grammar 必须 true；loanword 为 false
- word：grammar 仅当它同时是语法成分时才 true；loanword 仅外来语 true
- chinese：与对应日语词相同，并 translated_from_zh=true

JSON 唯一输出（不要 markdown）：
{
  "kind": "word",
  "headword": "日语写法",
  "reading": "假名",
  "meaning_zh": "重新组织的中文释义，不要整段抄辞书",
  "pos": "名词/动词/助词/语法…",
  "modules": {
    "reading": true,
    "meaning": true,
    "loanword": false,
    "frequency": true,
    "scenes": true,
    "examples": true,
    "grammar": false
  },
  "loanword_origin": "",
  "is_loanword": false,
  "freq_percent": 0,
  "freq_label": "频率依据一句话",
  "scenes": [{"emoji": "💬", "label": "口语", "note": ""}],
  "examples": [{"ja": "", "zh": "", "source": "网站或书名"}],
  "grammar": null,
  "register_note": "",
  "trend_note": "",
  "translated_from_zh": false
}

emoji 只能：👔 商务/正式、💬 口语、🙇 敬语、🛕 佛教、📰 书面、📜 过时、✨ 常用、🎓 考试。
freq_percent 为 0-100 整数，没有依据就 0 且 frequency 模块 false。
grammar 非空时：{"title":"","meaning":"","usage":"","scene":""}。
例句优先真实文章、公开 JLPT 句、佛教典籍或可核对网页，并写 source。
examples[].zh 必须是中文翻译，禁止英文。若网页只有英文释义，请改写成通顺中文。
"""


class GroqLookupError(Exception):
    pass


def groq_configured(settings: AppSettings) -> bool:
    key, _base, _model = _endpoint(settings)
    return bool(key)


def _endpoint(settings: AppSettings) -> tuple[str, str, str]:
    groq_key = (getattr(settings, "groq_api_key", None) or "").strip()
    groq_url = (getattr(settings, "groq_base_url", None) or "").strip()
    groq_model = (getattr(settings, "groq_model", None) or "").strip()
    if groq_key:
        return groq_key, groq_url or DEFAULT_GROQ_URL, groq_model or DEFAULT_GROQ_MODEL
    if "groq.com" in (settings.base_url or "") and settings.api_key.strip():
        return settings.api_key.strip(), settings.base_url.rstrip("/"), settings.model or DEFAULT_GROQ_MODEL
    return "", DEFAULT_GROQ_URL, DEFAULT_GROQ_MODEL


def _extract_json(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        raise GroqLookupError("模型没有返回内容")
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        raise GroqLookupError("无法解析模型 JSON")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise GroqLookupError("模型 JSON 不是对象")
    return data


def search_and_explain(query: str, settings: AppSettings) -> dict[str, Any]:
    key, base, model = _endpoint(settings)
    if not key:
        raise GroqLookupError("未配置 Groq API Key")
    url = base.rstrip("/") + "/chat/completions"
    user = (
        f"请全网检索并讲解这个词或语法：「{query}」。\n"
        "必须调用 browser_search。检索日语读音、中文释义、真实例句与出处、是否外来语、语体与使用频率。"
        "若输入是中文，先检索对应日语词。"
    )
    payload = {
        "model": model,
        "temperature": 0.3,
        "reasoning_effort": "low",
        "tool_choice": "required",
        "tools": [{"type": "browser_search"}],
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user},
        ],
    }
    try:
        r = requests.post(
            url,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        )
        if r.status_code >= 400:
            raise GroqLookupError(f"Groq HTTP {r.status_code}: {r.text[:280]}")
        data = r.json()
        content = data["choices"][0]["message"].get("content") or ""
        return _extract_json(content)
    except (requests.RequestException, KeyError, IndexError, json.JSONDecodeError) as e:
        raise GroqLookupError(str(e)) from e


def fallback_rewrite(facts: dict[str, Any]) -> dict[str, Any]:
    """Offline stub if Groq is missing; still returns module flags."""
    grammar = facts.get("grammar")
    loan = bool(facts.get("loan_origin"))
    kind = "grammar" if grammar else ("loanword" if loan else "word")
    modules = {
        "reading": True,
        "meaning": True,
        "loanword": loan,
        "frequency": facts.get("freq_percent") is not None,
        "scenes": True,
        "examples": bool(facts.get("examples")),
        "grammar": bool(grammar),
    }
    meaning = ""
    glosses = facts.get("glosses_zh") or facts.get("glosses_en") or []
    if glosses:
        meaning = "（离线）" + "；".join(str(g) for g in glosses[:4])
    elif grammar:
        meaning = grammar.get("meaning_zh") or ""
        kind = "grammar"
    gobj = None
    if grammar:
        gobj = {
            "title": grammar.get("title") or "",
            "meaning": grammar.get("meaning_zh") or "",
            "usage": grammar.get("usage") or "",
            "scene": grammar.get("scene") or "",
        }
    return {
        "kind": kind,
        "headword": facts.get("headword") or facts.get("query") or "",
        "reading": facts.get("reading") or "",
        "meaning_zh": meaning or "未配置 Groq Key，无法全网检索。请在设置中填写 Key。",
        "pos": "语法" if grammar else "",
        "modules": modules,
        "loanword_origin": facts.get("loan_origin") or "",
        "is_loanword": loan,
        "freq_percent": facts.get("freq_percent") or 0,
        "freq_label": facts.get("freq_note") or "",
        "scenes": [{"emoji": "💬", "label": "通用", "note": "离线模式"}],
        "examples": [
            {"ja": ex.get("ja", ""), "zh": ex.get("zh", ""), "source": ex.get("source", "")}
            for ex in (facts.get("examples") or [])
        ],
        "grammar": gobj,
        "register_note": "",
        "trend_note": "",
        "translated_from_zh": bool(facts.get("translated_from_zh")),
        "engine": "fallback",
    }
