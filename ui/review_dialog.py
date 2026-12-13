"""Vocabulary review: prompt first, then meaning modules, then next word."""

from __future__ import annotations

import json
import time
from typing import Any, Callable, Optional

import customtkinter as ctk

from database.db import Database, Vocabulary
from ui import theme
from ui.smooth_scroll import SmoothScrollFrame
from ui.widgets.lookup_sheet import LookupResultSheet
from ui.win_scroll import belongs_to, register_gesture, scroll_canvas, find_scroll_canvas, find_smooth_frame, unregister_gesture


class ReviewDialog(ctk.CTkToplevel):
    MODE_READING = "reading"
    MODE_WORD = "word"

    def __init__(
        self,
        parent: ctk.CTk,
        db: Database,
        category: Optional[str] = None,
        on_close_refresh: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.category = category
        self.on_close_refresh = on_close_refresh
        self.items: list[Vocabulary] = db.list_vocabulary_for_review(category=category, limit=80)
        self.index = 0
        self.mode = self.MODE_READING
        self.revealed = False
        self._wheel_acc = 0
        self._wheel_at = 0.0
        self._gesture_lock_until = 0.0

        self.title("复习模式")
        self.geometry("880x720")
        self.minsize(720, 560)
        self.transient(parent)
        self.configure(fg_color=theme.APP_BG)

        if not self.items:
            ctk.CTkLabel(self, text="没有可复习的词汇，请先添加或调整筛选。").pack(padx=24, pady=24)
            ctk.CTkButton(self, text="关闭", command=self.destroy).pack(pady=8)
            return

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        self.mode_seg = ctk.CTkSegmentedButton(
            top,
            values=["看汉字猜读音", "看意思猜词"],
            command=self._on_mode_change,
        )
        self.mode_seg.set("看汉字猜读音")
        self.mode_seg.pack(side="left")
        self.progress_label = ctk.CTkLabel(top, text="", text_color=theme.MUTED_TEXT)
        self.progress_label.pack(side="right")

        self.prompt_box = ctk.CTkFrame(self, fg_color=theme.CARD_BG, corner_radius=14, border_width=1, border_color=theme.BORDER)
        self.prompt_box.grid(row=1, column=0, sticky="ew", padx=16, pady=8)
        self.prompt_label = ctk.CTkLabel(
            self.prompt_box, text="", font=ctk.CTkFont(size=36, weight="bold")
        )
        self.prompt_label.pack(pady=(28, 8))
        self.hint_label = ctk.CTkLabel(
            self.prompt_box,
            text="先想答案。点「下一个」或触控板二指下滑，会先出示释义。",
            text_color=theme.MUTED_TEXT,
        )
        self.hint_label.pack(pady=(0, 20))

        self.sheet_host = SmoothScrollFrame(self, fg_color="transparent")
        self.sheet_host.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 4))
        self.sheet_host.grid_columnconfigure(0, weight=1)
        self.result_sheet = LookupResultSheet(
            self.sheet_host,
            show_toolbar=False,
        )
        self.result_sheet.grid(row=0, column=0, sticky="ew")

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=3, column=0, sticky="ew", padx=16, pady=16)
        self.prev_btn = ctk.CTkButton(
            bottom,
            text="上一个",
            width=110,
            height=40,
            fg_color="transparent",
            border_width=1,
            border_color=theme.BORDER,
            text_color=theme.ACCENT,
            command=self._prev,
        )
        self.prev_btn.pack(side="left", padx=4)
        self.next_btn = ctk.CTkButton(
            bottom,
            text="下一个",
            width=110,
            height=40,
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER,
            command=self._next,
        )
        self.next_btn.pack(side="left", padx=4)
        ctk.CTkButton(bottom, text="关闭", width=90, height=40, command=self._close).pack(side="right", padx=4)
        self.status = ctk.CTkLabel(bottom, text="", text_color=theme.MUTED_TEXT)
        self.status.pack(side="left", padx=16)

        self._refresh_prompt()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Left>", lambda _e: self._prev())
        self.bind("<Right>", lambda _e: self._next())
        self.bind("<space>", lambda _e: self._next())
        register_gesture(self._on_trackpad)
        self.focus_set()
        try:
            from ui.win_scroll import enable_win_compositing

            self.after(200, lambda: enable_win_compositing(self))
        except Exception:
            pass

    def _on_mode_change(self, value: str) -> None:
        self.mode = self.MODE_READING if value == "看汉字猜读音" else self.MODE_WORD
        self._refresh_prompt()

    def _current(self) -> Vocabulary:
        return self.items[self.index % len(self.items)]

    def _refresh_prompt(self) -> None:
        item = self._current()
        self.revealed = False
        self.progress_label.configure(text=f"{self.index + 1} / {len(self.items)}")
        self.next_btn.configure(text="下一个")
        self.status.configure(text="触控板二指下滑＝下一个")
        self.result_sheet.clear(animate=False)
        if self.mode == self.MODE_READING:
            self.prompt_label.configure(text=item.kanji)
            self.hint_label.configure(text="请回忆读音。点「下一个」或二指下滑，先出示释义和模块。")
        else:
            self.prompt_label.configure(text=item.meaning_zh or "（无释义）")
            self.hint_label.configure(text="请回忆日语词条。点「下一个」或二指下滑，先出示释义和模块。")

    def _payload(self, item: Vocabulary) -> dict[str, Any]:
        raw = (item.lookup_json or "").strip()
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and parsed:
                    parsed["ok"] = True
                    parsed["from_memory"] = True
                    return parsed
            except json.JSONDecodeError:
                pass
        hit = self.db.find_memory_lookup(item.kanji)
        if hit:
            _v, data = hit
            return data
        return {
            "ok": True,
            "kind": "grammar" if item.category == "grammar" else "word",
            "headword": item.kanji,
            "reading": item.reading,
            "meaning_zh": item.meaning_zh,
            "from_memory": True,
            "engine": "memory",
            "modules": {
                "reading": True,
                "meaning": bool(item.meaning_zh),
                "loanword": False,
                "frequency": False,
                "scenes": False,
                "examples": bool(item.example_ja),
                "grammar": item.category == "grammar",
            },
            "examples": (
                [{"ja": item.example_ja, "zh": "", "source": "词库"}] if item.example_ja else []
            ),
        }

    def _reveal(self) -> None:
        item = self._current()
        self.revealed = True
        self.next_btn.configure(text="下一个")
        self.status.configure(text="再按「下一个」或再下滑，进入下一词")
        if self.mode == self.MODE_READING:
            self.hint_label.configure(text=f"读音：{item.reading}")
        else:
            self.hint_label.configure(text=f"{item.kanji}（{item.reading}）")
        self.result_sheet.show(self._payload(item))

    def _prev(self) -> None:
        if not self.items:
            return
        if self.revealed:
            self._refresh_prompt()
            return
        self.index = (self.index - 1) % len(self.items)
        self._refresh_prompt()

    def _next(self) -> None:
        if not self.items:
            return
        if not self.revealed:
            self._reveal()
            return
        self.db.record_vocabulary_review(self._current().id)
        self.index += 1
        if self.index >= len(self.items):
            self.index = 0
            self.items = self.db.list_vocabulary_for_review(category=self.category, limit=80)
            if not self.items:
                self.status.configure(text="本轮复习已完成")
                return
        self._refresh_prompt()

    def _on_trackpad(self, event: Any, target: Any) -> bool:
        if not belongs_to(target, self):
            return False
        now = time.perf_counter()
        if now < self._gesture_lock_until:
            return True
        delta = int(getattr(event, "delta", 0) or 0)
        if getattr(event, "num", None) == 5:
            delta = -120
        elif getattr(event, "num", None) == 4:
            delta = 120
        if now - self._wheel_at > 0.24:
            self._wheel_acc = 0
        self._wheel_at = now
        self._wheel_acc += delta
        if not self.revealed:
            if self._wheel_acc <= -180 or self._wheel_acc >= 180:
                self._wheel_acc = 0
                self._gesture_lock_until = now + 0.35
                self._next()
                return True
            return True
        if self._wheel_acc <= -720:
            self._wheel_acc = 0
            self._gesture_lock_until = now + 0.4
            self._next()
            return True
        if self._wheel_acc >= 720:
            self._wheel_acc = 0
            self._gesture_lock_until = now + 0.4
            self._prev()
            return True
        smooth = find_smooth_frame(target) or self.sheet_host
        if callable(getattr(smooth, "scroll_by", None)):
            from ui.win_scroll import scroll_steps

            smooth.scroll_by(scroll_steps(event))
            return True
        canvas = find_scroll_canvas(target) or getattr(self.sheet_host, "_parent_canvas", None)
        if canvas is not None:
            scroll_canvas(canvas, event)
        return True

    def _close(self) -> None:
        unregister_gesture(self._on_trackpad)
        if self.on_close_refresh:
            self.on_close_refresh()
        self.destroy()
