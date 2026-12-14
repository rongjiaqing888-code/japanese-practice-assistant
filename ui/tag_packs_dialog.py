"""Manage custom tags and download word packs."""

from __future__ import annotations

import threading
from typing import Callable, Optional

import customtkinter as ctk

from database.db import Database
from database.packs.manifest import WORD_PACKS, pack_by_key
from ui import theme
from ui.windowing import present_dialog
from utils.pack_install import PackInstallError, install_pack


class TagPacksDialog(ctk.CTkToplevel):
    def __init__(
        self,
        parent: ctk.CTk,
        db: Database,
        vocab_id: Optional[int] = None,
        on_done: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.vocab_id = vocab_id
        self.on_done = on_done
        self.title("标签与词包下载")
        self.geometry("680x560")
        self.configure(fg_color=theme.APP_BG)
        present_dialog(self, parent)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(
            self,
            text="词包从云端下载后写入词库。内容尚未发布的包会提示「尚未上线」。",
            wraplength=620,
            justify="left",
        ).grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        tag_row = ctk.CTkFrame(self, fg_color="transparent")
        tag_row.grid(row=1, column=0, sticky="ew", padx=16, pady=8)
        tag_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(tag_row, text="新建标签").grid(row=0, column=0, padx=(0, 8))
        self.new_tag_entry = ctk.CTkEntry(tag_row, placeholder_text="例如：驾驶用语")
        self.new_tag_entry.grid(row=0, column=1, sticky="ew")
        ctk.CTkButton(tag_row, text="添加", width=80, command=self._add_tag).grid(row=0, column=2, padx=8)

        self.status = ctk.CTkLabel(self, text="", text_color=theme.MUTED_TEXT, anchor="w")
        self.status.grid(row=2, column=0, sticky="ew", padx=16)

        self.pack_host = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.pack_host.grid(row=3, column=0, sticky="nsew", padx=12, pady=8)
        self.pack_host.grid_columnconfigure(0, weight=1)
        self._render_packs()

        ctk.CTkButton(self, text="关闭", width=90, command=self._close).grid(
            row=4, column=0, padx=16, pady=12, sticky="e"
        )

    def _render_packs(self) -> None:
        for w in self.pack_host.winfo_children():
            w.destroy()
        installed = {p["key"]: p for p in self.db.list_word_packs()}
        for i, pack in enumerate(WORD_PACKS):
            row = ctk.CTkFrame(self.pack_host, fg_color=theme.CARD_BG, corner_radius=10)
            row.grid(row=i, column=0, sticky="ew", padx=4, pady=5)
            row.grid_columnconfigure(0, weight=1)
            st = installed.get(pack.key, {}).get("status") or pack.status
            ctk.CTkLabel(
                row,
                text=f"{pack.name_zh}\n{pack.description}",
                justify="left",
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=12, pady=10)
            if st == "installed" and pack.key in {"core", "buddhist_dict"}:
                ctk.CTkLabel(row, text="已内置", text_color=theme.MUTED_TEXT).grid(row=0, column=1, padx=12)
            elif st == "installed":
                ctk.CTkLabel(row, text="已安装", text_color=theme.MUTED_TEXT).grid(row=0, column=1, padx=8)
                ctk.CTkButton(
                    row, text="重新下载", width=88, command=lambda k=pack.key: self._download(k)
                ).grid(row=0, column=2, padx=8)
            else:
                ctk.CTkButton(
                    row, text="下载", width=88, fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER,
                    command=lambda k=pack.key: self._download(k),
                ).grid(row=0, column=1, padx=12)

    def _download(self, key: str) -> None:
        pack = pack_by_key(key)
        if pack is None:
            return
        from utils.paths import get_bundled_pack_zip

        has_file = get_bundled_pack_zip(pack.key).exists() or bool((pack.download_url or "").strip())
        if not has_file:
            self.status.configure(text=f"「{pack.name_zh}」尚未上线，下载功能已就绪，词包发布后即可点下载。")
            return
        self.status.configure(text=f"正在安装 {pack.name_zh}…")

        def work() -> None:
            try:
                msg = install_pack(self.db, pack)
            except PackInstallError as e:
                msg = str(e)
            except Exception as e:
                msg = f"安装失败：{e}"
            self.after(0, lambda: self._after_dl(msg))

        threading.Thread(target=work, daemon=True).start()

    def _after_dl(self, msg: str) -> None:
        self.status.configure(text=msg)
        self._render_packs()
        if self.on_done:
            self.on_done()

    def _add_tag(self) -> None:
        name = self.new_tag_entry.get().strip()
        if not name:
            return
        self.db.ensure_tag(name, builtin=False)
        self.new_tag_entry.delete(0, "end")
        if self.on_done:
            self.on_done()

    def _close(self) -> None:
        if self.on_done:
            self.on_done()
        self.destroy()
