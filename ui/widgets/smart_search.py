"""Search entry with predictive suggestions."""

from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

from database.constants import CATEGORY_LABELS
from database.db import Database, Vocabulary
from ui import theme

_IGNORE_KEYS = {
    "Shift_L",
    "Shift_R",
    "Control_L",
    "Control_R",
    "Alt_L",
    "Alt_R",
    "Win_L",
    "Win_R",
    "Caps_Lock",
    "Num_Lock",
    "Left",
    "Right",
    "Up",
    "Down",
    "Home",
    "End",
    "Next",
    "Prior",
    "Tab",
    "Return",
    "Escape",
    "ISO_Left_Tab",
}


class SmartSearchBar(ctk.CTkFrame):
    def __init__(
        self,
        master,
        db: Database,
        *,
        get_category: Callable[[], Optional[str]],
        get_tag: Callable[[], Optional[str]],
        on_query_change: Optional[Callable[[str], None]] = None,
        on_pick: Callable[[Vocabulary], None],
        on_submit: Optional[Callable[[str], None]] = None,
        placeholder: str = "查词：汉字 / 读音 / 中文… 已录入则直接从词库取出",
        **kwargs,
    ) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = db
        self.get_category = get_category
        self.get_tag = get_tag
        self.on_query_change = on_query_change
        self.on_pick = on_pick
        self.on_submit = on_submit
        self._after_id: Optional[str] = None
        self._last_q = ""
        self._last_ids: tuple[int, ...] = ()
        self._popup_shown = False
        self._items: list[Vocabulary] = []
        self._rows: list[ctk.CTkLabel] = []

        self.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(self, placeholder_text=placeholder, height=40, font=ctk.CTkFont(size=16))
        self.entry.grid(row=0, column=0, sticky="ew")
        self.entry.bind("<KeyRelease>", self._on_key)
        self.entry.bind("<Return>", self._submit)
        self.entry.bind("<FocusOut>", lambda _e: self.after(220, self._hide_popup))
        self.entry.bind("<Down>", self._focus_first_suggestion)

        self.popup = ctk.CTkToplevel(self)
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        try:
            self.popup.attributes("-topmost", True)
        except Exception:
            pass
        self.suggest_frame = ctk.CTkFrame(self.popup, fg_color=theme.CARD_BG, corner_radius=8)
        self.suggest_frame.pack(fill="both", expand=True, padx=1, pady=1)
        for i in range(8):
            lab = ctk.CTkLabel(
                self.suggest_frame,
                text="",
                anchor="w",
                height=28,
                fg_color="transparent",
            )
            lab.pack(fill="x", padx=8, pady=1)
            self._bind_row(lab, i)
            self._rows.append(lab)

    def get_query(self) -> str:
        return self.entry.get().strip()

    def set_query(self, text: str) -> None:
        self.entry.delete(0, "end")
        self.entry.insert(0, text)
        self._last_q = text.strip()

    def _submit(self, _event=None) -> str:
        self._hide_popup()
        if self.on_submit:
            self.on_submit(self.get_query())
        return "break"

    def _on_key(self, event=None) -> None:
        if event is not None and getattr(event, "keysym", "") in _IGNORE_KEYS:
            return
        if self._after_id:
            self.after_cancel(self._after_id)
        self._after_id = self.after(280, self._refresh)

    def _refresh(self) -> None:
        self._after_id = None
        q = self.get_query()
        if q == self._last_q:
            return
        self._last_q = q
        if self.on_query_change:
            self.on_query_change(q)
        if len(q) < 1:
            self._hide_popup()
            return
        items = self.db.suggest_vocabulary(
            q,
            category=self.get_category(),
            tag_name=self.get_tag(),
            limit=8,
        )
        if not items:
            self._hide_popup()
            return
        ids = tuple(v.id for v in items)
        if ids != self._last_ids or not self._popup_shown:
            self._fill_rows(items)
            self._last_ids = ids
        self._place_popup()

    def _bind_row(self, lab: ctk.CTkLabel, index: int) -> None:
        def click(_e=None, i: int = index) -> None:
            self._click_index(i)

        def enter(_e=None, w: ctk.CTkLabel = lab) -> None:
            w.configure(fg_color=theme.TERM_CHIP)

        def leave(_e=None, w: ctk.CTkLabel = lab) -> None:
            w.configure(fg_color="transparent")

        lab.bind("<Button-1>", click)
        lab.bind("<Enter>", enter)
        lab.bind("<Leave>", leave)

        def bind_inner() -> None:
            for w in lab.winfo_children():
                w.bind("<Button-1>", click)
                w.bind("<Enter>", enter)
                w.bind("<Leave>", leave)

        self.after(0, bind_inner)

    def _click_index(self, index: int) -> None:
        if 0 <= index < len(self._items):
            self._pick(self._items[index])

    def _fill_rows(self, items: list[Vocabulary]) -> None:
        self._items = items
        for i, lab in enumerate(self._rows):
            if i < len(items):
                v = items[i]
                cat = CATEGORY_LABELS.get(v.category, v.category)
                lab.configure(text=f"{v.kanji}  {v.reading}  [{cat}]  {v.meaning_zh[:24]}")
                if not lab.winfo_ismapped():
                    lab.pack(fill="x", padx=8, pady=1)
            else:
                lab.pack_forget()

    def _place_popup(self) -> None:
        self.update_idletasks()
        x = self.entry.winfo_rootx()
        y = self.entry.winfo_rooty() + self.entry.winfo_height()
        w = max(self.entry.winfo_width(), 420)
        self.popup.geometry(f"{w}x232+{x}+{y}")
        if not self._popup_shown:
            self.popup.deiconify()
            self._popup_shown = True

    def _pick(self, item: Vocabulary) -> None:
        self.set_query(item.kanji)
        self._hide_popup()
        self.on_pick(item)

    def _hide_popup(self) -> None:
        if self._popup_shown:
            self.popup.withdraw()
            self._popup_shown = False
        self._last_ids = ()

    def _focus_first_suggestion(self, _event=None) -> str:
        if self._items:
            self._click_index(0)
        return "break"
