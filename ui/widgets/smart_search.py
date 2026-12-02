"""Search entry with predictive suggestions."""

from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

from database.constants import CATEGORY_LABELS
from database.db import Database, Vocabulary


class SmartSearchBar(ctk.CTkFrame):
    def __init__(
        self,
        master,
        db: Database,
        *,
        get_category: Callable[[], Optional[str]],
        get_tag: Callable[[], Optional[str]],
        on_query_change: Callable[[str], None],
        on_pick: Callable[[Vocabulary], None],
        **kwargs,
    ) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = db
        self.get_category = get_category
        self.get_tag = get_tag
        self.on_query_change = on_query_change
        self.on_pick = on_pick
        self._after_id: Optional[str] = None

        self.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(self, placeholder_text="智能检索：输入汉字/读音/释义…")
        self.entry.grid(row=0, column=0, sticky="ew")
        self.entry.bind("<KeyRelease>", self._on_key)
        self.entry.bind("<FocusOut>", lambda _e: self.after(200, self._hide_popup))
        self.entry.bind("<Down>", self._focus_first_suggestion)

        self.popup = ctk.CTkToplevel(self)
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        self.popup.attributes("-topmost", True)
        self.suggest_frame = ctk.CTkScrollableFrame(self.popup, width=420, height=180)
        self.suggest_frame.pack(fill="both", expand=True)

    def get_query(self) -> str:
        return self.entry.get().strip()

    def _on_key(self, _event=None) -> None:
        if self._after_id:
            self.after_cancel(self._after_id)
        self._after_id = self.after(120, self._refresh)

    def _refresh(self) -> None:
        q = self.get_query()
        self.on_query_change(q)
        if len(q) < 1:
            self._hide_popup()
            return
        items = self.db.suggest_vocabulary(
            q,
            category=self.get_category(),
            tag_name=self.get_tag(),
            limit=10,
        )
        if not items:
            self._hide_popup()
            return
        self._show_suggestions(items)

    def _show_suggestions(self, items: list[Vocabulary]) -> None:
        for w in self.suggest_frame.winfo_children():
            w.destroy()
        for v in items:
            cat = CATEGORY_LABELS.get(v.category, v.category)
            label = f"{v.kanji}  {v.reading}  [{cat}]  {v.meaning_zh[:24]}"
            btn = ctk.CTkButton(
                self.suggest_frame,
                text=label,
                anchor="w",
                height=28,
                fg_color="transparent",
                hover_color=("gray85", "gray30"),
                command=lambda item=v: self._pick(item),
            )
            btn.pack(fill="x", pady=1)

        self.update_idletasks()
        x = self.entry.winfo_rootx()
        y = self.entry.winfo_rooty() + self.entry.winfo_height()
        w = max(self.entry.winfo_width(), 420)
        self.popup.geometry(f"{w}x190+{x}+{y}")
        self.popup.deiconify()

    def _pick(self, item: Vocabulary) -> None:
        self.entry.delete(0, "end")
        self.entry.insert(0, item.kanji)
        self._hide_popup()
        self.on_pick(item)

    def _hide_popup(self) -> None:
        self.popup.withdraw()

    def _focus_first_suggestion(self, _event=None) -> str:
        children = self.suggest_frame.winfo_children()
        if children:
            children[0].focus_set()
        return "break"