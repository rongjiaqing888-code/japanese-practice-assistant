"""Backward-compatible lookup home: the combined UI lives on WordCardsHome."""

from __future__ import annotations

from typing import Any, Callable, Optional

import customtkinter as ctk

from config.settings import AppSettings
from database.db import Database
from ui.word_cards_home import WordCardsHome


class LookupHome(ctk.CTkFrame):
    def __init__(
        self,
        master: Any,
        db: Database,
        get_settings: Callable[[], AppSettings],
        *,
        on_open_review: Optional[Callable[[], None]] = None,
        on_vocab_changed: Optional[Callable[[], None]] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.home = WordCardsHome(self, db, get_settings=get_settings)
        self.home.pack(fill="both", expand=True)
        self.on_open_review = on_open_review
        self.on_vocab_changed = on_vocab_changed
