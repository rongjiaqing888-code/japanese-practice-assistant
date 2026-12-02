"""Main application window."""

from __future__ import annotations

import customtkinter as ctk

from config.settings import AppSettings, load_settings, save_settings
from database.db import Database
from ui.chat_tab import ChatTab
from ui.settings_dialog import SettingsDialog
from ui.vocabulary_tab import VocabularyTab


class JapanesePracticeApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.settings = load_settings()
        self.db = Database()
        self.db.initialize()

        self.title("日语修行助手")
        self.geometry("1100x720")
        self.minsize(900, 600)

        try:
            ctk.set_appearance_mode(self.settings.appearance_mode)
        except ValueError:
            ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top_bar = ctk.CTkFrame(self, height=52, corner_radius=0)
        top_bar.grid(row=0, column=0, sticky="ew")
        top_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            top_bar,
            text="日语修行助手",
            font=ctk.CTkFont(size=22, weight="bold"),
        ).grid(row=0, column=0, padx=20, pady=12, sticky="w")

        ctk.CTkButton(top_bar, text="设置", width=80, command=self._open_settings).grid(
            row=0, column=2, padx=16, pady=12
        )

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=12, pady=12)
        self.tabs.add("日常交流练习")
        self.tabs.add("佛教用语学习")

        self.vocab_tab = VocabularyTab(self.tabs.tab("佛教用语学习"), self.db)
        self.vocab_tab.pack(fill="both", expand=True)

        self.chat_tab = ChatTab(
            self.tabs.tab("日常交流练习"),
            self.db,
            get_settings=lambda: self.settings,
            on_vocab_changed=self.vocab_tab.refresh_list,
        )
        self.chat_tab.pack(fill="both", expand=True)

    def _open_settings(self) -> None:
        def on_saved(s: AppSettings) -> None:
            self.settings = s
            save_settings(s)

        SettingsDialog(self, self.settings, on_saved)