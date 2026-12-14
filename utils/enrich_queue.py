"""Background lookup backfill: imported ids or all rows missing modules."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Optional

from api.pitch import attach_pitch
from api.word_lookup import lookup_word, save_lookup_to_vocab
from config.settings import AppSettings, load_settings
from database.db import Database

_lock = threading.Lock()
_state: dict[str, Any] = {
    "running": False,
    "cancel": False,
    "done": 0,
    "total": 0,
    "ok": 0,
    "failed": 0,
    "current": "",
    "message": "",
}
_thread: Optional[threading.Thread] = None


def snapshot() -> dict[str, Any]:
    with _lock:
        return dict(_state)


def cancel() -> None:
    with _lock:
        _state["cancel"] = True


def is_running() -> bool:
    with _lock:
        return bool(_state["running"])


def start(
    db: Database,
    vocab_ids: list[int],
    *,
    settings: Optional[AppSettings] = None,
    on_tick: Optional[Callable[[dict[str, Any]], None]] = None,
) -> bool:
    global _thread
    ids = [int(i) for i in vocab_ids if i]
    if not ids:
        return False
    with _lock:
        if _state["running"]:
            return False
        _state.update(
            running=True,
            cancel=False,
            done=0,
            total=len(ids),
            ok=0,
            failed=0,
            current="",
            message=f"准备补全 {len(ids)} 个词",
        )

    def work() -> None:
        cfg = settings or load_settings()
        for i, vid in enumerate(ids, start=1):
            with _lock:
                if _state["cancel"]:
                    _state["message"] = "已停止"
                    break
            vocab = db.get_vocabulary(vid)
            if not vocab:
                with _lock:
                    _state["done"] = i
                    _state["failed"] += 1
                continue
            with _lock:
                _state["current"] = vocab.kanji
                _state["message"] = f"补全中 {i}/{len(ids)}"
            try:
                from api.pitch import ensure_kanjium, reset_index

                if i == 1:
                    ensure_kanjium()
                    reset_index()
                result = lookup_word(vocab.kanji or vocab.reading, db=db, settings=cfg, force=True)
                if result.get("ok"):
                    attach_pitch(result)
                    save_lookup_to_vocab(db, result)
                    with _lock:
                        _state["ok"] += 1
                else:
                    with _lock:
                        _state["failed"] += 1
            except Exception:
                with _lock:
                    _state["failed"] += 1
            with _lock:
                _state["done"] = i
            if on_tick and (i == 1 or i % 5 == 0 or i == len(ids)):
                try:
                    on_tick(snapshot())
                except Exception:
                    pass
            time.sleep(0.15)
        with _lock:
            _state["running"] = False
            if not _state["cancel"]:
                _state["message"] = f"完成 {_state['ok']}/{_state['total']}（失败 {_state['failed']}）"
            if on_tick:
                try:
                    on_tick(snapshot())
                except Exception:
                    pass

    _thread = threading.Thread(target=work, daemon=True)
    _thread.start()
    return True


def ids_missing_modules(db: Database) -> list[int]:
    out: list[int] = []
    for v in db.search_vocabulary():
        raw = (v.lookup_json or "").strip()
        if not raw:
            out.append(v.id)
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            out.append(v.id)
            continue
        if not isinstance(data, dict) or not (data.get("meaning_zh") or "").strip():
            out.append(v.id)
    return out
