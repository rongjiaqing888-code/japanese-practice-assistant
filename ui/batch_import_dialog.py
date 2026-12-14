"""Batch paste dialog for offline vocabulary import."""

from __future__ import annotations

from typing import Callable, Optional, Union

import customtkinter as ctk

from database.db import Database
from ui import theme
from ui.windowing import present_dialog
from utils.vocab_import import parse_vocab_bulk_text
from utils.vocab_import_apply import apply_vocab_import

DoneFn = Union[Callable[[], None], Callable[[list[int]], None]]


class BatchImportDialog(ctk.CTkToplevel):
    def __init__(
        self,
        parent: ctk.CTk,
        db: Database,
        on_done: Optional[DoneFn] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.on_done = on_done
        self.title("批量导入词库（离线）")
        self.geometry("720x560")
        self.minsize(600, 480)
        self.configure(fg_color=theme.APP_BG)
        present_dialog(self, parent)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        hint = (
            "格式示例：\n"
            "日常词库：創立、そうりつ、创立。学科、がっか、学科。\n"
            "佛教词库：籠山、ろうざん、笼山。文法词库：は、助词、主题标记。\n"
            "（词条、读音、释义；释义可省略。同分区同汉字将覆盖更新。）"
        )
        ctk.CTkLabel(self, text=hint, justify="left", anchor="w", text_color="gray").grid(
            row=0, column=0, sticky="ew", padx=16, pady=(16, 8)
        )

        self.text = ctk.CTkTextbox(self, height=280)
        self.text.grid(row=1, column=0, sticky="nsew", padx=16, pady=8)

        self.preview = ctk.CTkLabel(self, text="预览：—", justify="left", anchor="w")
        self.preview.grid(row=2, column=0, sticky="ew", padx=16, pady=8)

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=3, column=0, sticky="e", padx=16, pady=16)
        ctk.CTkButton(btns, text="预览解析", width=100, command=self._preview).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="导入", width=100, command=self._import).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="关闭", width=80, command=self.destroy).pack(side="left", padx=4)

    def _preview(self) -> None:
        raw = self.text.get("1.0", "end").strip()
        parsed = parse_vocab_bulk_text(raw)
        if not parsed.entries:
            self.preview.configure(text="预览：未解析到词条。" + (f" {parsed.errors[0]}" if parsed.errors else ""))
            return
        lines = [f"{e.category[:1]} {e.kanji}（{e.reading}）{e.meaning_zh or '—'}" for e in parsed.entries[:12]]
        suffix = f" … 共 {len(parsed.entries)} 条" if len(parsed.entries) > 12 else f" 共 {len(parsed.entries)} 条"
        self.preview.configure(text="预览：\n" + "\n".join(lines) + suffix)

    def _notify(self, ids: list[int]) -> None:
        if not self.on_done:
            return
        try:
            self.on_done(ids)  # type: ignore[misc]
        except TypeError:
            self.on_done()  # type: ignore[misc]

    def _import(self) -> None:
        raw = self.text.get("1.0", "end").strip()
        if not raw:
            return
        report, _, message = apply_vocab_import(self.db, raw)
        ids = list(report.vocab_ids)
        self._notify(ids)
        top = ctk.CTkToplevel(self)
        top.title("导入结果")
        top.geometry("480x280")
        present_dialog(top, self)
        ctk.CTkLabel(top, text=message, justify="left", wraplength=440).pack(padx=16, pady=16, fill="both", expand=True)
        ctk.CTkButton(top, text="确定", command=top.destroy).pack(pady=8)
