"""Offline Buddhist / vocabulary lookup panel."""

from __future__ import annotations

import customtkinter as ctk

from database.db import Database
from utils.offline_translate import format_lookup_results, offline_lookup


class OfflineLookupPanel(ctk.CTkFrame):
    def __init__(self, master, db: Database, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.db = db
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self,
            text="离线查词 / 佛教辞书",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, padx=12, pady=(12, 4), sticky="w")

        ctk.CTkLabel(
            self,
            text="无需联网。检索词库与内置佛教辞书（假名/汉字/中文关键词均可）。",
            text_color="gray",
        ).grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=2, column=0, sticky="ew", padx=12, pady=4)
        row.grid_columnconfigure(0, weight=1)
        self.query = ctk.CTkEntry(row, placeholder_text="输入：法華経 / 止観 / 三昧 …")
        self.query.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.query.bind("<Return>", lambda _e: self._run())
        ctk.CTkButton(row, text="查询", width=100, command=self._run).grid(row=0, column=1)

        self.output = ctk.CTkTextbox(self, height=280)
        self.output.grid(row=3, column=0, sticky="nsew", padx=12, pady=12)
        self.grid_rowconfigure(3, weight=1)

    def _run(self) -> None:
        q = self.query.get().strip()
        hits = offline_lookup(self.db, q)
        text = format_lookup_results(q, hits)
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)