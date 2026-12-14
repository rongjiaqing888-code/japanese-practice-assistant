"""Full vocabulary entry with clickable related terms and navigation stack."""

from __future__ import annotations

import threading
from typing import Callable, Optional

import customtkinter as ctk

from api.word_lookup import lookup_word, save_lookup_to_vocab
from database.constants import CATEGORY_LABELS
from database.db import Database, Vocabulary
from ui import theme
from ui.widgets.detail_body import DetailBodyPanel


class VocabDetailDialog(ctk.CTkToplevel):
    def __init__(
        self,
        parent: ctk.CTk,
        db: Database,
        vocab_id: int,
        *,
        on_vocab_changed: Optional[Callable[[], None]] = None,
        nav_stack: Optional[list[int]] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.on_vocab_changed = on_vocab_changed
        self._nav_stack: list[int] = list(nav_stack or [])
        self._vocab_id = vocab_id
        self._inline_terms: list[dict[str, str]] = []
        self._loading = False

        self.title("词条详情")
        self.geometry("640x560")
        self.minsize(520, 440)
        self.configure(fg_color=theme.APP_BG)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(self, fg_color=theme.CARD_BG, corner_radius=8)
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        top.grid_columnconfigure(0, weight=1)

        nav_row = ctk.CTkFrame(top, fg_color="transparent")
        nav_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 4))
        self.back_btn = ctk.CTkButton(
            nav_row,
            text="← 返回上一词",
            width=120,
            fg_color="transparent",
            text_color=theme.ACCENT,
            hover_color=theme.TERM_CHIP,
            command=self._go_back,
        )
        self.back_btn.pack(side="left")
        self.back_btn.pack_forget()

        self.head_label = ctk.CTkLabel(
            top,
            text="",
            font=ctk.CTkFont(size=22, weight="bold"),
            anchor="w",
            justify="left",
        )
        self.head_label.grid(row=1, column=0, sticky="ew", padx=12, pady=4)

        self.meta_label = ctk.CTkLabel(
            top,
            text="",
            font=ctk.CTkFont(size=13),
            text_color=theme.MUTED_TEXT,
            anchor="w",
            justify="left",
        )
        self.meta_label.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 8))

        action_row = ctk.CTkFrame(top, fg_color="transparent")
        action_row.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 12))
        ctk.CTkButton(
            action_row,
            text="联网刷新释义",
            width=120,
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER,
            command=self._refresh_enrich,
        ).pack(side="left", padx=(0, 8))
        self.status_label = ctk.CTkLabel(
            action_row,
            text="",
            text_color=theme.MUTED_TEXT,
            anchor="w",
        )
        self.status_label.pack(side="left", fill="x", expand=True)

        self.terms_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.terms_frame.grid(row=1, column=0, sticky="ew", padx=16, pady=4)
        ctk.CTkLabel(
            self.terms_frame,
            text="相关词（点击加入词库或打开）",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=theme.MUTED_TEXT,
            anchor="w",
        ).pack(anchor="w", pady=(0, 4))
        self.terms_chip_row = ctk.CTkFrame(self.terms_frame, fg_color="transparent")
        self.terms_chip_row.pack(fill="x")

        self.body = DetailBodyPanel(self)
        self.body.grid(row=2, column=0, sticky="nsew", padx=16, pady=8)

        ctk.CTkButton(self, text="关闭", width=90, command=self.destroy).grid(
            row=3, column=0, pady=(0, 16)
        )

        self._load_vocab(vocab_id)
        from ui.windowing import present_dialog

        present_dialog(self, parent)

    def _load_vocab(self, vocab_id: int) -> None:
        self._vocab_id = vocab_id
        vocab = self.db.get_vocabulary(vocab_id)
        if not vocab:
            self.head_label.configure(text="词条不存在")
            return
        self._render(vocab)
        if self._nav_stack:
            self.back_btn.pack(side="left")
        else:
            self.back_btn.pack_forget()

    def _render(self, vocab: Vocabulary) -> None:
        cat = CATEGORY_LABELS.get(vocab.category, vocab.category)
        tags = ", ".join(self.db.get_vocab_tag_names(vocab.id)) or "（无）"
        meaning = vocab.meaning_zh or "（未填写简短释义）"
        self.head_label.configure(text=f"{vocab.kanji}  【{vocab.reading}】")
        enriched = f" · 已补全 {vocab.enriched_at}" if vocab.enriched_at else ""
        self.meta_label.configure(
            text=f"分区：{cat}  |  标签：{tags}\n释义：{meaning}{enriched}"
        )
        self.body.set_content(vocab.detail_ja, vocab.detail_zh)
        combined = f"{vocab.detail_ja}\n{vocab.detail_zh}"
        self._rebuild_term_chips_from_text(combined)

    def _rebuild_term_chips_from_text(self, detail_zh: str) -> None:
        for w in self.terms_chip_row.winfo_children():
            w.destroy()
        if not detail_zh:
            ctk.CTkLabel(
                self.terms_chip_row,
                text="（补全后会出现可点相关词）",
                text_color=theme.MUTED_TEXT,
            ).pack(anchor="w")
            return
        from utils.term_extract import extract_inline_terms

        self._inline_terms = extract_inline_terms(detail_zh, [])
        if not self._inline_terms:
            ctk.CTkLabel(
                self.terms_chip_row,
                text="（未发现预设相关词）",
                text_color=theme.MUTED_TEXT,
            ).pack(anchor="w")
            return
        for item in self._inline_terms:
            term = item["term"]
            ctk.CTkButton(
                self.terms_chip_row,
                text=term,
                width=72,
                height=28,
                fg_color=theme.TERM_CHIP,
                text_color=("gray10", "gray10"),
                hover_color=theme.TERM_CHIP_HOVER,
                command=lambda t=term: self._on_term_click(t),
            ).pack(side="left", padx=4, pady=2)

    def _on_term_click(self, term: str) -> None:
        existing = self.db.find_vocabulary_id_by_kanji(term)
        if existing is not None:
            self._nav_stack.append(self._vocab_id)
            self._load_vocab(existing)
            return

        def work() -> None:
            from config.settings import load_settings

            result = lookup_word(term, db=self.db, settings=load_settings(), force=False)

            def finish() -> None:
                vid = None
                if result.get("ok"):
                    vid = save_lookup_to_vocab(self.db, result)
                if vid is None:
                    self.status_label.configure(text=result.get("error") or "未能加入词库")
                    return
                if self.on_vocab_changed:
                    self.on_vocab_changed()
                self._nav_stack.append(self._vocab_id)
                self._load_vocab(vid)

            self.after(0, finish)

        self.status_label.configure(text=f"正在获取「{term}」…")
        threading.Thread(target=work, daemon=True).start()

    def _go_back(self) -> None:
        if not self._nav_stack:
            return
        prev = self._nav_stack.pop()
        self._load_vocab(prev)

    def _refresh_enrich(self) -> None:
        if self._loading:
            return
        vocab = self.db.get_vocabulary(self._vocab_id)
        if not vocab:
            return
        self._loading = True
        self.status_label.configure(text="联网补全中…")

        def work() -> None:
            from config.settings import load_settings

            result = lookup_word(
                vocab.kanji, db=self.db, settings=load_settings(), force=True
            )
            self.after(0, lambda: self._apply_enrich_result(result))

        threading.Thread(target=work, daemon=True).start()

    def _apply_enrich_result(self, result: dict) -> None:
        self._loading = False
        try:
            if not result.get("ok"):
                self.status_label.configure(text=result.get("error") or "未获取到可用详解")
                return
            save_lookup_to_vocab(self.db, result)
            if self.on_vocab_changed:
                self.on_vocab_changed()
            vocab = self.db.get_vocabulary(self._vocab_id)
            if vocab:
                self._render(vocab)
            src = result.get("engine") or "lookup"
            self.status_label.configure(text=f"来源：{src}")
        except Exception as e:
            self.status_label.configure(text=f"失败：{e}")