"""Simple vocabulary review mode."""

from __future__ import annotations

import random
from typing import Callable, Optional

import customtkinter as ctk

from database.db import Database, Vocabulary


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
        random.shuffle(self.items)
        self.index = 0
        self.mode = self.MODE_READING
        self.revealed = False

        self.title("复习模式")
        self.geometry("640x480")
        self.transient(parent)

        if not self.items:
            ctk.CTkLabel(self, text="没有可复习的词汇，请先添加或调整筛选。").pack(padx=24, pady=24)
            ctk.CTkButton(self, text="关闭", command=self.destroy).pack(pady=8)
            return

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=16)
        self.mode_seg = ctk.CTkSegmentedButton(
            top,
            values=["看汉字猜读音", "看意思猜词"],
            command=self._on_mode_change,
        )
        self.mode_seg.set("看汉字猜读音")
        self.mode_seg.pack(side="left")

        self.progress_label = ctk.CTkLabel(top, text="")
        self.progress_label.pack(side="right")

        self.card = ctk.CTkFrame(self)
        self.card.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        self.prompt_label = ctk.CTkLabel(
            self.card, text="", font=ctk.CTkFont(size=28, weight="bold")
        )
        self.prompt_label.pack(pady=(40, 16))

        self.hint_label = ctk.CTkLabel(self.card, text="想一想答案，然后点击「显示答案」", text_color="gray")
        self.hint_label.pack(pady=8)

        self.answer_label = ctk.CTkLabel(
            self.card, text="", font=ctk.CTkFont(size=18), wraplength=560, justify="center"
        )
        self.answer_label.pack(pady=16)

        self.example_label = ctk.CTkLabel(
            self.card, text="", wraplength=560, justify="center", text_color="gray"
        )
        self.example_label.pack(pady=8)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=16, pady=16)

        ctk.CTkButton(bottom, text="显示答案", command=self._reveal).pack(side="left", padx=4)
        ctk.CTkButton(bottom, text="下一题", command=self._next).pack(side="left", padx=4)
        ctk.CTkButton(bottom, text="关闭", command=self._close).pack(side="right", padx=4)

        self._refresh_card()

        self.protocol("WM_DELETE_WINDOW", self._close)

    def _on_mode_change(self, value: str) -> None:
        self.mode = self.MODE_READING if value == "看汉字猜读音" else self.MODE_WORD
        self.revealed = False
        self._refresh_card()

    def _current(self) -> Vocabulary:
        return self.items[self.index % len(self.items)]

    def _refresh_card(self) -> None:
        item = self._current()
        self.progress_label.configure(text=f"{self.index + 1} / {len(self.items)}")
        self.revealed = False
        self.answer_label.configure(text="")
        self.example_label.configure(text="")

        if self.mode == self.MODE_READING:
            self.prompt_label.configure(text=item.kanji)
            self.hint_label.configure(text="请回忆读音（假名）")
        else:
            self.prompt_label.configure(text=item.meaning_zh)
            self.hint_label.configure(text="请回忆日语词条与读音")

    def _reveal(self) -> None:
        item = self._current()
        if self.mode == self.MODE_READING:
            self.answer_label.configure(text=f"读音：{item.reading}\n意思：{item.meaning_zh}")
        else:
            self.answer_label.configure(text=f"{item.kanji}（{item.reading}）")
        self.example_label.configure(text=f"例句：{item.example_ja}" if item.example_ja else "")
        self.revealed = True

    def _next(self) -> None:
        self.index += 1
        if self.index >= len(self.items):
            self.index = 0
            random.shuffle(self.items)
        self._refresh_card()

    def _close(self) -> None:
        if self.on_close_refresh:
            self.on_close_refresh()
        self.destroy()