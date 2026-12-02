"""Manage custom tags and view word pack roadmap."""

from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

from database.db import Database
from database.packs.manifest import WORD_PACKS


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
        self.title("标签与单词包")
        self.geometry("640x520")
        self.transient(parent)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self,
            text="标签用于跨分区聚合（如「寺庙」「人名」）。可多标签；下方词包将逐步上线。",
            wraplength=580,
            justify="left",
        ).grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        tag_row = ctk.CTkFrame(self, fg_color="transparent")
        tag_row.grid(row=1, column=0, sticky="ew", padx=16, pady=8)
        tag_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(tag_row, text="新建标签").grid(row=0, column=0, padx=(0, 8))
        self.new_tag_entry = ctk.CTkEntry(tag_row, placeholder_text="例如：驾驶用语")
        self.new_tag_entry.grid(row=0, column=1, sticky="ew")
        ctk.CTkButton(tag_row, text="添加", width=80, command=self._add_tag).grid(row=0, column=2, padx=8)

        if vocab_id is not None:
            ctk.CTkLabel(self, text=f"当前词条 id={vocab_id} 的标签（逗号分隔）", anchor="w").grid(
                row=2, column=0, padx=16, pady=(8, 0), sticky="w"
            )
            self.vocab_tags_entry = ctk.CTkEntry(self)
            self.vocab_tags_entry.grid(row=3, column=0, sticky="ew", padx=16, pady=8)
            self.vocab_tags_entry.insert(0, ", ".join(db.get_vocab_tag_names(vocab_id)))
            ctk.CTkButton(self, text="保存词条标签", command=self._save_vocab_tags).grid(
                row=4, column=0, padx=16, pady=4, sticky="w"
            )
        else:
            ctk.CTkLabel(self, text="全部标签", font=ctk.CTkFont(weight="bold")).grid(
                row=2, column=0, padx=16, pady=8, sticky="w"
            )

        self.pack_list = ctk.CTkTextbox(self, height=220)
        row_pack = 5 if vocab_id else 3
        self.grid_rowconfigure(row_pack, weight=1)
        self.pack_list.grid(row=row_pack, column=0, sticky="nsew", padx=16, pady=8)
        self._reload_lists(row_pack)

        ctk.CTkButton(self, text="关闭", width=90, command=self._close).grid(
            row=row_pack + 1, column=0, padx=16, pady=12, sticky="e"
        )

    def _reload_lists(self, tag_row: int) -> None:
        if self.vocab_id is None:
            tags = ", ".join(t["name"] for t in self.db.list_tags())
            ctk.CTkLabel(self, text=tags or "（尚无标签）", wraplength=580, justify="left").grid(
                row=tag_row - 1, column=0, padx=16, sticky="w"
            )
        lines = ["【单词包路线图】\n"]
        for p in WORD_PACKS:
            lines.append(f"• {p.name_zh}（{p.key}）— {p.status}\n  {p.description}")
        self.pack_list.insert("1.0", "\n".join(lines))
        self.pack_list.configure(state="disabled")

    def _add_tag(self) -> None:
        name = self.new_tag_entry.get().strip()
        if not name:
            return
        self.db.ensure_tag(name, builtin=False)
        self.new_tag_entry.delete(0, "end")
        if self.on_done:
            self.on_done()

    def _save_vocab_tags(self) -> None:
        if self.vocab_id is None:
            return
        raw = self.vocab_tags_entry.get()
        names = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        self.db.set_vocab_tags(self.vocab_id, names)
        if self.on_done:
            self.on_done()

    def _close(self) -> None:
        if self.on_done:
            self.on_done()
        self.destroy()