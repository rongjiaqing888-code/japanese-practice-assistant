"""Settings dialog for Groq lookup key and appearance."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from config.settings import DEFAULT_GROQ_MODEL, DEFAULT_GROQ_URL, AppSettings, save_settings
from ui.windowing import present_dialog


class SettingsDialog(ctk.CTkToplevel):
    def __init__(self, parent: ctk.CTk, settings: AppSettings, on_saved: Callable[[AppSettings], None]) -> None:
        super().__init__(parent)
        self.settings = settings
        self.on_saved = on_saved
        self.title("设置")
        self.geometry("560x460")
        self.resizable(False, False)

        self.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self, text="Groq API Key", anchor="w").grid(
            row=0, column=0, padx=16, pady=(20, 8), sticky="w"
        )
        self.api_key_entry = ctk.CTkEntry(self, show="*", placeholder_text="gsk_...")
        self.api_key_entry.grid(row=0, column=1, padx=16, pady=(20, 8), sticky="ew")
        try:
            self.api_key_entry.insert(0, settings.groq_api_key or settings.api_key or "")
        except Exception:
            pass

        ctk.CTkLabel(self, text="API 地址", anchor="w").grid(row=1, column=0, padx=16, pady=8, sticky="w")
        self.base_url_entry = ctk.CTkEntry(self)
        self.base_url_entry.grid(row=1, column=1, padx=16, pady=8, sticky="ew")
        self.base_url_entry.insert(0, settings.groq_base_url or DEFAULT_GROQ_URL)

        ctk.CTkLabel(self, text="模型", anchor="w").grid(row=2, column=0, padx=16, pady=8, sticky="w")
        self.model_entry = ctk.CTkEntry(self)
        self.model_entry.grid(row=2, column=1, padx=16, pady=8, sticky="ew")
        self.model_entry.insert(0, settings.groq_model or DEFAULT_GROQ_MODEL)

        ctk.CTkLabel(self, text="外观模式", anchor="w").grid(row=3, column=0, padx=16, pady=8, sticky="w")
        self.appearance_combo = ctk.CTkComboBox(self, values=["Dark", "Light", "System"])
        self.appearance_combo.set(settings.appearance_mode)
        self.appearance_combo.grid(row=3, column=1, padx=16, pady=8, sticky="ew")

        hint = ctk.CTkLabel(
            self,
            text="已内置 Groq Key，朋友打开即可查词。也可改成自己的 Key。查词使用 openai/gpt-oss-120b 全网检索。",
            wraplength=500,
            justify="left",
            text_color="gray",
        )
        hint.grid(row=4, column=0, columnspan=2, padx=16, pady=16, sticky="w")

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=5, column=0, columnspan=2, padx=16, pady=(8, 20), sticky="e")
        ctk.CTkButton(btn_frame, text="取消", width=100, command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btn_frame, text="保存", width=100, command=self._save).pack(side="right")
        present_dialog(self, parent)

    def _save(self) -> None:
        key = self.api_key_entry.get().strip()
        url = self.base_url_entry.get().strip() or DEFAULT_GROQ_URL
        model = self.model_entry.get().strip() or DEFAULT_GROQ_MODEL
        self.settings.groq_api_key = key
        self.settings.groq_base_url = url
        self.settings.groq_model = model
        self.settings.api_key = key
        self.settings.base_url = url
        self.settings.model = model
        self.settings.appearance_mode = self.appearance_combo.get()
        save_settings(self.settings)
        try:
            ctk.set_appearance_mode(self.settings.appearance_mode)
        except ValueError:
            pass
        if self.on_saved:
            self.on_saved(self.settings)
        self.destroy()
