"""Reliable multiline detail text (avoids disabled CTkTextbox render bugs)."""

from __future__ import annotations

import customtkinter as ctk

from ui import theme


class DetailBodyPanel(ctk.CTkFrame):
    def __init__(self, master: ctk.CTkFrame, **kwargs) -> None:
        super().__init__(master, fg_color=theme.CARD_BG, corner_radius=8, **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self._wrap = 560

        ctk.CTkLabel(
            self,
            text="日文详解",
            anchor="w",
            font=ctk.CTkFont(weight="bold"),
            text_color=theme.ACCENT,
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(12, 4))

        self._ja_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", height=130)
        self._ja_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        self._ja_label = ctk.CTkLabel(
            self._ja_scroll,
            text="",
            justify="left",
            anchor="nw",
            wraplength=self._wrap,
            text_color=("gray15", "gray15"),
        )
        self._ja_label.pack(fill="x", anchor="w")

        ctk.CTkLabel(
            self,
            text="中文详解",
            anchor="w",
            font=ctk.CTkFont(weight="bold"),
            text_color=theme.ACCENT,
        ).grid(row=2, column=0, sticky="w", padx=12, pady=(8, 4))

        self._zh_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", height=160)
        self._zh_scroll.grid(row=3, column=0, sticky="nsew", padx=8, pady=(4, 12))
        self._zh_label = ctk.CTkLabel(
            self._zh_scroll,
            text="",
            justify="left",
            anchor="nw",
            wraplength=self._wrap,
            text_color=("gray15", "gray15"),
        )
        self._zh_label.pack(fill="x", anchor="w")

        self.bind("<Configure>", self._on_configure)

    def _on_configure(self, _event: object = None) -> None:
        w = max(320, self.winfo_width() - 48)
        self._wrap = w
        self._ja_label.configure(wraplength=w)
        self._zh_label.configure(wraplength=w)

    def set_content(self, detail_ja: str, detail_zh: str) -> None:
        ja = detail_ja.strip() or "（暂无日文详解）"
        zh = detail_zh.strip() or "（暂无中文详解，可点「联网刷新释义」）"
        self._ja_label.configure(text=ja)
        self._zh_label.configure(text=zh)
        self._on_configure()