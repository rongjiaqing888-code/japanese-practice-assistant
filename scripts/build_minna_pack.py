"""Build 大家的日语初级Ⅰ pack (lessons 1–25) from MinnaNoDS + Chinese glosses."""

from __future__ import annotations

import json
import re
import sys
import time
import zipfile
from pathlib import Path
from typing import Any
from urllib.request import urlretrieve

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

YAML_URL = "https://raw.githubusercontent.com/vitto4/MinnaNoDS/main/minna-no-ds.yaml"
YAML_PATH = ROOT / "data" / "minna-no-ds.yaml"
CACHE_PATH = ROOT / "data" / "pack_cache" / "minna_zh.json"
OUT_ZIP = ROOT / "data" / "packs" / "minna_shokyu_1.zip"
SOURCE_NOTE = "词表课次来自 MinnaNoDS（配合教材使用，非官方课本复制件）"

GRAMMAR_HINT = re.compile(
    r"particle|suffix|prefix|copula|conjugat|question marker|object marker",
    re.I,
)
PARTICLES = {
    "は",
    "が",
    "を",
    "に",
    "で",
    "と",
    "も",
    "の",
    "か",
    "ね",
    "よ",
    "から",
    "まで",
    "より",
    "や",
    "へ",
    "です",
    "ます",
}


def _load_yaml() -> dict[str, Any]:
    import yaml

    YAML_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not YAML_PATH.exists() or YAML_PATH.stat().st_size < 1000:
        print("downloading MinnaNoDS…")
        urlretrieve(YAML_URL, YAML_PATH)
    return yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))


def _keep_edition(item: dict[str, Any]) -> bool:
    ed = item.get("edition") or []
    if not ed:
        return True
    return 2 in ed or "2" in ed


def _collect_book1(ds: dict[str, Any]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for n in range(1, 26):
        rows = ds.get(f"lesson-{n:02d}") or []
        for item in rows:
            if not isinstance(item, dict) or not _keep_edition(item):
                continue
            kana = str(item.get("kana") or "").strip()
            kanji_raw = item.get("kanji")
            kanji = str(kanji_raw).strip() if kanji_raw else kana
            if not kanji and not kana:
                continue
            meaning = item.get("meaning") or {}
            en = str(meaning.get("en") or "").strip()
            key = (kanji, kana or kanji)
            row = merged.get(key)
            if row is None:
                merged[key] = {
                    "kanji": kanji,
                    "reading": kana or kanji,
                    "meaning_en": en,
                    "lessons": [n],
                }
            else:
                if n not in row["lessons"]:
                    row["lessons"].append(n)
                if en and not row["meaning_en"]:
                    row["meaning_en"] = en
    return list(merged.values())


def _is_grammar(kanji: str, reading: str, en: str) -> bool:
    if reading in PARTICLES or kanji in PARTICLES:
        return True
    return bool(GRAMMAR_HINT.search(en or ""))


def _load_cache() -> dict[str, str]:
    if CACHE_PATH.exists():
        try:
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _save_cache(cache: dict[str, str]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")


def _translate_batch(items: list[dict[str, Any]], cache: dict[str, str]) -> None:
    from api.groq_rewrite import GroqLookupError, _endpoint
    from config.settings import load_settings

    need = [it for it in items if it["meaning_en"] and it["meaning_en"] not in cache]
    if not need:
        return
    settings = load_settings()
    key, base, model = _endpoint(settings)
    if not key:
        from api.translate_free import translate_text

        for it in need:
            zh = translate_text(it["meaning_en"], "en", "zh-CN") or it["meaning_en"]
            cache[it["meaning_en"]] = zh
            time.sleep(0.35)
        return

    url = base.rstrip("/") + "/chat/completions"
    import requests

    chunk = 24
    for i in range(0, len(need), chunk):
        part = need[i : i + chunk]
        payload_in = [{"i": j, "en": it["meaning_en"]} for j, it in enumerate(part)]
        body = {
            "model": model,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "system",
                    "content": "把日语教材词表的英文释义译成简短中文（词性级，不要整句讲解）。只输出 JSON 数组：[{\"i\":0,\"zh\":\"我\"}]",
                },
                {"role": "user", "content": json.dumps(payload_in, ensure_ascii=False)},
            ],
        }
        try:
            r = requests.post(
                url,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=body,
                timeout=90,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"].get("content") or ""
            match = re.search(r"\[[\s\S]*\]", content)
            arr = json.loads(match.group(0) if match else content)
            for rec in arr:
                idx = int(rec.get("i"))
                zh = str(rec.get("zh") or "").strip()
                if 0 <= idx < len(part) and zh:
                    cache[part[idx]["meaning_en"]] = zh
        except (GroqLookupError, Exception) as e:
            print("batch translate fail, fallback:", e)
            from api.translate_free import translate_text

            for it in part:
                if it["meaning_en"] in cache:
                    continue
                zh = translate_text(it["meaning_en"], "en", "zh-CN") or it["meaning_en"]
                cache[it["meaning_en"]] = zh
        print(f"translated {min(i + chunk, len(need))}/{len(need)}")
        _save_cache(cache)
        time.sleep(0.4)


def _modules(item: dict[str, Any], zh: str, grammar: bool) -> dict[str, Any]:
    from api.pitch import attach_pitch

    lessons = "、".join(f"第{n}课" for n in item["lessons"])
    data: dict[str, Any] = {
        "ok": True,
        "kind": "grammar" if grammar else "word",
        "engine": "pack",
        "query": item["kanji"],
        "headword": item["kanji"],
        "reading": item["reading"],
        "meaning_zh": zh,
        "pos": "语法" if grammar else "",
        "modules": {
            "reading": True,
            "meaning": bool(zh),
            "loanword": False,
            "frequency": False,
            "scenes": True,
            "examples": False,
            "grammar": grammar,
            "audio": True,
        },
        "scenes": [{"emoji": "🎓", "label": "初级教材", "note": f"大家的日语初级Ⅰ {lessons}"}],
        "examples": [],
        "freq_percent": 0,
        "pack_key": "minna_shokyu_1",
        "source_note": SOURCE_NOTE,
    }
    if grammar:
        data["grammar"] = {
            "title": item["kanji"],
            "meaning": zh,
            "usage": "",
            "scene": f"初级Ⅰ {lessons}",
        }
    attach_pitch(data)
    return data


def main() -> None:
    from api.pitch import ensure_kanjium, reset_index

    print("loading yaml")
    ds = _load_yaml()
    items = _collect_book1(ds)
    print("unique book1 words", len(items))
    cache = _load_cache()
    _translate_batch(items, cache)
    _save_cache(cache)
    print("kanjium")
    ensure_kanjium()
    reset_index()

    OUT_ZIP.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for it in items:
        zh = cache.get(it["meaning_en"]) or it["meaning_en"]
        grammar = _is_grammar(it["kanji"], it["reading"], it["meaning_en"])
        lookup = _modules(it, zh, grammar)
        rec = {
            "kanji": it["kanji"],
            "reading": it["reading"],
            "meaning_zh": zh,
            "example_ja": "",
            "category": "daily",
            "tags": [f"第{n}课" for n in it["lessons"]]
            + ["大家的日语初级Ⅰ"]
            + (["语法点"] if grammar else []),
            "lookup_json": lookup,
        }
        lines.append(json.dumps(rec, ensure_ascii=False))

    meta = {
        "key": "minna_shokyu_1",
        "name_zh": "大家的日语初级Ⅰ常用词",
        "version": 1,
        "count": len(lines),
        "license_note": SOURCE_NOTE,
        "lessons": "1-25",
    }
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("pack.json", json.dumps(meta, ensure_ascii=False, indent=2))
        zf.writestr("entries.jsonl", "\n".join(lines) + "\n")
    print("wrote", OUT_ZIP, "bytes", OUT_ZIP.stat().st_size, "entries", len(lines))


if __name__ == "__main__":
    main()
