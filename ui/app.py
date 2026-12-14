"""Main application window."""

from __future__ import annotations

import customtkinter as ctk

from config.settings import AppSettings, load_settings, save_settings
from database.db import Database
from ui import theme
from ui.review_dialog import ReviewDialog
from ui.settings_dialog import SettingsDialog
from ui.onboarding import OnboardingDialog
from ui.win_scroll import install as install_win_scroll
from ui.windowing import present_dialog
from ui.word_cards_home import WordCardsHome


class JapanesePracticeApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        install_win_scroll(self)
        self.settings = load_settings()
        self.db = Database()
        self.db.initialize()

        self.title("日语修行助手")
        self.geometry("1150x740")
        self.minsize(920, 620)
        self.configure(fg_color=theme.APP_BG)

        try:
            ctk.set_appearance_mode(self.settings.appearance_mode)
        except ValueError:
            ctk.set_appearance_mode("Light")
        ctk.set_default_color_theme(self.settings.color_theme or "blue")

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._nav_value = ctk.StringVar(value="词库")

        sidebar = ctk.CTkFrame(self, width=200, corner_radius=0, fg_color=theme.SIDEBAR_BG)
        sidebar.grid(row=0, column=0, sticky="nsw")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(
            sidebar,
            text="日语修行助手",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=theme.ACCENT,
        ).pack(anchor="w", padx=20, pady=(24, 8))

        ctk.CTkLabel(
            sidebar,
            text="查词即词库",
            font=ctk.CTkFont(size=12),
            text_color=theme.MUTED_TEXT,
        ).pack(anchor="w", padx=20, pady=(0, 20))

        nav = ctk.CTkSegmentedButton(
            sidebar,
            values=["词库", "复习"],
            variable=self._nav_value,
            command=self._on_nav,
            orientation="vertical",
            fg_color=theme.CARD_BG,
            selected_color=theme.ACCENT,
            selected_hover_color=theme.ACCENT_HOVER,
        )
        nav.pack(fill="x", padx=16, pady=8)

        ctk.CTkButton(
            sidebar,
            text="新手教程",
            fg_color="transparent",
            border_width=1,
            border_color=theme.BORDER,
            text_color=theme.ACCENT,
            hover_color=theme.TERM_CHIP,
            command=self._open_onboarding,
        ).pack(side="bottom", fill="x", padx=16, pady=(0, 8))
        ctk.CTkButton(
            sidebar,
            text="设置",
            fg_color="transparent",
            border_width=1,
            border_color=theme.BORDER,
            text_color=theme.ACCENT,
            hover_color=theme.TERM_CHIP,
            command=self._open_settings,
        ).pack(side="bottom", fill="x", padx=16, pady=20)

        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=0, column=1, sticky="nsew", padx=12, pady=12)
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self.cards_home = WordCardsHome(
            self.content,
            self.db,
            get_settings=lambda: self.settings,
        )
        self.cards_home.pack(fill="both", expand=True)
        self._onboard_dlg = None
        self._settings_dlg = None
        self.after(500, self._maybe_onboarding)

    def _maybe_onboarding(self) -> None:
        if self.settings.tutorial_done:
            return
        self._open_onboarding(mark_done=True)

    def _open_onboarding(self, *_args, mark_done: bool = False) -> None:
        dlg = getattr(self, "_onboard_dlg", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    present_dialog(dlg, self)
                    return
            except Exception:
                pass

        def done() -> None:
            if mark_done or not self.settings.tutorial_done:
                self.settings.tutorial_done = True
                save_settings(self.settings)

        self._onboard_dlg = OnboardingDialog(self, done)

    def _on_nav(self, value: str) -> None:
        if value == "复习":
            self._nav_value.set("词库")
            self._open_review()

    def _open_review(self) -> None:
        ReviewDialog(self, self.db, on_close_refresh=self.cards_home.refresh)

    def _open_settings(self) -> None:
        dlg = getattr(self, "_settings_dlg", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    present_dialog(dlg, self)
                    return
            except Exception:
                pass

        def on_saved(s: AppSettings) -> None:
            self.settings = s
            save_settings(s)
            try:
                ctk.set_appearance_mode(s.appearance_mode)
            except ValueError:
                pass

        try:
            self._settings_dlg = SettingsDialog(self, self.settings, on_saved)
        except Exception as exc:
            from tkinter import messagebox

            messagebox.showerror("设置", f"无法打开设置：{exc}")
