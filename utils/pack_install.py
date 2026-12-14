"""Download and install vocabulary packs from a zip URL (entries.jsonl)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from database.db import Database
from database.packs.manifest import WordPackInfo
from utils.paths import get_bundled_pack_zip, get_pack_cache_dir


class PackInstallError(RuntimeError):
    pass


def install_pack(db: Database, pack: WordPackInfo) -> str:
    bundled = get_bundled_pack_zip(pack.key)
    if bundled.exists() and bundled.stat().st_size > 64:
        return install_pack_from_zip(db, pack.key, bundled)
    return install_pack_from_url(db, pack)


def install_pack_from_url(db: Database, pack: WordPackInfo) -> str:
    url = (pack.download_url or "").strip()
    if not url:
        raise PackInstallError("这个词包还没有发布下载地址。")
    dest = get_pack_cache_dir() / f"{pack.key}.zip"
    try:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
    except Exception as e:
        raise PackInstallError(f"下载失败：{e}") from e
    dest.write_bytes(r.content)
    return install_pack_from_zip(db, pack.key, dest)


def install_pack_from_zip(db: Database, pack_key: str, zip_path: Path) -> str:
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as e:
        raise PackInstallError("压缩包损坏，不是有效的词包。") from e
    names = zf.namelist()
    jsonl_name = next((n for n in names if n.replace("\\", "/").endswith("entries.jsonl")), "")
    if not jsonl_name:
        raise PackInstallError("词包里没有 entries.jsonl。")
    raw = zf.read(jsonl_name).decode("utf-8")
    added = 0
    updated = 0
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row: dict[str, Any] = json.loads(line)
        except json.JSONDecodeError:
            continue
        kanji = str(row.get("kanji") or "").strip()
        reading = str(row.get("reading") or "").strip()
        if not kanji:
            continue
        meaning = str(row.get("meaning_zh") or "").strip()
        example = str(row.get("example_ja") or "").strip()
        category = str(row.get("category") or "daily").strip() or "daily"
        if category not in {"daily", "buddhist", "grammar"}:
            category = "daily"
        lookup_json = row.get("lookup_json")
        if isinstance(lookup_json, dict):
            lookup_s = json.dumps(lookup_json, ensure_ascii=False)
        else:
            lookup_s = str(lookup_json or "").strip()
        existed = db.find_vocabulary_id(kanji, category)
        if existed is None:
            vid = db.add_vocabulary(kanji, reading or kanji, meaning, example, category)
            added += 1
        else:
            db.update_vocabulary(existed, kanji, reading or kanji, meaning, example, category)
            vid = existed
            updated += 1
        if lookup_s:
            db.update_vocabulary_enrichment(
                vid,
                detail_zh=meaning,
                detail_ja=example,
                reading=reading or None,
                meaning_zh=meaning or None,
                example_ja=example or None,
                lookup_json=lookup_s,
            )
        tags = row.get("tags") or []
        if isinstance(tags, str):
            tags = [p.strip() for p in tags.replace("，", ",").split(",") if p.strip()]
        extra = [pack_key]
        names = [str(t).strip() for t in list(tags) + extra if str(t).strip()]
        if names:
            existing = db.get_vocab_tag_names(vid)
            merged = list(dict.fromkeys(existing + names))
            db.set_vocab_tags(vid, merged)
    db.mark_pack_installed(pack_key)
    return f"已安装「{pack_key}」：新增 {added}，更新 {updated}"


def looks_like_url(value: str) -> bool:
    try:
        u = urlparse(value)
    except Exception:
        return False
    return u.scheme in {"http", "https"} and bool(u.netloc)
