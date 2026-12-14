"""Vocabulary management tab with tags, grammar partition, smart search."""

from __future__ import annotations

import sqlite3
import threading
from typing import Callable, Optional

import customtkinter as ctk

from api.word_lookup import lookup_as_vocab_fields, lookup_word
from database.constants import CATEGORY_LABELS
from database.db import Database, Vocabulary
from ui import theme
from ui.batch_import_dialog import BatchImportDialog
from ui.offline_lookup_panel import OfflineLookupPanel
from ui.review_dialog import ReviewDialog
from ui.tag_packs_dialog import TagPacksDialog
from ui.vocab_detail_dialog import VocabDetailDialog
from ui.widgets.smart_search import SmartSearchBar


class VocabEditDialog(ctk.CTkToplevel):
    def __init__(
        self,
        parent: ctk.CTkFrame,
        title: str,
        vocab: Optional[Vocabulary],
        db: Database,
        on_save: Callable[[dict[str, str]], None],
        *,
        auto_enrich: bool = False,
    ) -> None:
        super().__init__(parent.winfo_toplevel())
        self.db = db
        self.on_save = on_save
        self.vocab = vocab
        self._enrich_pending = False
        self._detail_zh = vocab.detail_zh if vocab else ""
        self._detail_ja = vocab.detail_ja if vocab else ""
        self._lookup_json = vocab.lookup_json if vocab else ""
        self._enrich_sources = ""
        self.title(title)
        self.geometry("560x580")
        self.resizable(False, False)
        from ui.windowing import present_dialog

        present_dialog(self, parent.winfo_toplevel())
        self.configure(fg_color=theme.APP_BG)
        self.grid_columnconfigure(1, weight=1)

        fields = [
            ("汉字/词条", "kanji"),
            ("读音（假名）", "reading"),
            ("中文意思", "meaning_zh"),
            ("日语例句", "example_ja"),
        ]
        self.entries: dict[str, ctk.CTkEntry] = {}
        for i, (label, key) in enumerate(fields):
            ctk.CTkLabel(self, text=label, anchor="w").grid(
                row=i, column=0, padx=16, pady=10, sticky="w"
            )
            entry = ctk.CTkEntry(self)
            entry.grid(row=i, column=1, padx=16, pady=10, sticky="ew")
            if vocab:
                entry.insert(0, getattr(vocab, key))
            self.entries[key] = entry

        ctk.CTkLabel(self, text="分区", anchor="w").grid(row=4, column=0, padx=16, pady=10, sticky="w")
        self.category_combo = ctk.CTkComboBox(
            self,
            values=["日常用语 (daily)", "佛教用语 (buddhist)", "文法 (grammar)"],
        )
        self.category_combo.grid(row=4, column=1, padx=16, pady=10, sticky="ew")
        if vocab:
            mapping = {"daily": "日常用语 (daily)", "buddhist": "佛教用语 (buddhist)", "grammar": "文法 (grammar)"}
            self.category_combo.set(mapping.get(vocab.category, "日常用语 (daily)"))
        else:
            self.category_combo.set("日常用语 (daily)")

        ctk.CTkLabel(self, text="标签（逗号分隔）", anchor="w").grid(
            row=5, column=0, padx=16, pady=10, sticky="w"
        )
        self.tags_entry = ctk.CTkEntry(self, placeholder_text="名词, 佛学术语…")
        self.tags_entry.grid(row=5, column=1, padx=16, pady=10, sticky="ew")
        if vocab:
            self.tags_entry.insert(0, ", ".join(db.get_vocab_tag_names(vocab.id)))

        enrich_row = ctk.CTkFrame(self, fg_color="transparent")
        enrich_row.grid(row=6, column=0, columnspan=2, padx=16, pady=4, sticky="ew")
        ctk.CTkButton(
            enrich_row,
            text="联网补全（全网查词）",
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER,
            command=self._run_enrich,
        ).pack(side="left")
        self.enrich_status = ctk.CTkLabel(
            enrich_row,
            text="",
            text_color=theme.MUTED_TEXT,
            anchor="w",
        )
        self.enrich_status.pack(side="left", padx=12)

        ctk.CTkLabel(self, text="补全预览（日文在上，中文在下）", anchor="w").grid(
            row=7, column=0, columnspan=2, padx=16, pady=(8, 0), sticky="w"
        )
        self.preview_label = ctk.CTkLabel(
            self,
            text="",
            justify="left",
            anchor="nw",
            wraplength=480,
            text_color=("gray15", "gray15"),
        )
        self.preview_label.grid(row=8, column=0, columnspan=2, padx=16, pady=4, sticky="ew")
        if self._detail_zh or self._detail_ja:
            self._update_preview()

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=9, column=0, columnspan=2, padx=16, pady=20, sticky="e")
        ctk.CTkButton(btn_row, text="取消", width=90, command=self.destroy).pack(side="right", padx=4)
        ctk.CTkButton(btn_row, text="保存", width=90, command=self._save).pack(side="right", padx=4)

        if auto_enrich and not vocab:
            self.after(200, self._run_enrich)

    def _category_value(self) -> str:
        v = self.category_combo.get()
        if "grammar" in v:
            return "grammar"
        return "buddhist" if "buddhist" in v else "daily"

    def _update_preview(self) -> None:
        parts: list[str] = []
        if self._detail_ja:
            parts.append(self._detail_ja[:280])
        if self._detail_zh:
            parts.append(self._detail_zh[:280])
        text = "\n\n".join(parts) if parts else "（未获取到详解）"
        self.preview_label.configure(text=text[:560])

    def _run_enrich(self) -> None:
        if self._enrich_pending:
            return
        kanji = self.entries["kanji"].get().strip()
        reading = self.entries["reading"].get().strip()
        if not kanji and not reading:
            self._show_error("请先填写汉字或读音。")
            return
        self._enrich_pending = True
        self.enrich_status.configure(text="补全中…")

        def work() -> None:
            from config.settings import load_settings

            result = lookup_word(kanji or reading, db=self.db, settings=load_settings(), force=True)
            self.after(0, lambda: self._apply_enrich(result, overwrite_meaning=True))

        threading.Thread(target=work, daemon=True).start()

    def _apply_enrich(self, result: dict, *, overwrite_meaning: bool = False) -> None:
        self._enrich_pending = False
        if not result.get("ok"):
            self.enrich_status.configure(text=result.get("error") or "补全失败")
            return
        fields = lookup_as_vocab_fields(result)
        if fields["kanji"] and not self.entries["kanji"].get().strip():
            self.entries["kanji"].insert(0, fields["kanji"])
        if fields["reading"] and not self.entries["reading"].get().strip():
            self.entries["reading"].insert(0, fields["reading"])
        if fields["meaning_zh"] and (
            overwrite_meaning or not self.entries["meaning_zh"].get().strip()
        ):
            self.entries["meaning_zh"].delete(0, "end")
            self.entries["meaning_zh"].insert(0, fields["meaning_zh"][:200])
        if fields["example_ja"] and not self.entries["example_ja"].get().strip():
            self.entries["example_ja"].insert(0, fields["example_ja"])
        self._detail_zh = fields["detail_zh"]
        self._detail_ja = fields["detail_ja"]
        self._lookup_json = fields["lookup_json"]
        self._update_preview()
        src = result.get("engine") or "lookup"
        self.enrich_status.configure(text=f"来源：{src}")

    def _save(self) -> None:
        if self._enrich_pending:
            self._show_error("联网补全仍在进行，请稍候几秒后再保存。")
            return
        data = {k: e.get().strip() for k, e in self.entries.items()}
        if not data["kanji"] or not data["reading"]:
            self._show_error("请填写汉字/词条和读音。")
            return
        data["category"] = self._category_value()
        data["tags_raw"] = self.tags_entry.get().strip()
        data["detail_zh"] = self._detail_zh
        data["detail_ja"] = self._detail_ja
        data["lookup_json"] = self._lookup_json
        if not data["detail_zh"].strip() and not data["detail_ja"].strip():
            from utils.vocab_save import enrich_into_data

            enrich_into_data(self.db, data["kanji"], data["reading"], data, use_cache=True)
            self._detail_zh = str(data.get("detail_zh", ""))
            self._detail_ja = str(data.get("detail_ja", ""))
            self._lookup_json = str(data.get("lookup_json", ""))
            if data.get("meaning_zh") and not self.entries["meaning_zh"].get().strip():
                self.entries["meaning_zh"].insert(0, data["meaning_zh"][:200])
        data["detail_zh"] = self._detail_zh
        data["detail_ja"] = self._detail_ja
        data["lookup_json"] = self._lookup_json
        self.on_save(data)
        self.destroy()

    def _show_error(self, msg: str) -> None:
        dlg = ctk.CTkToplevel(self)
        dlg.title("提示")
        dlg.geometry("320x120")
        ctk.CTkLabel(dlg, text=msg, wraplength=280).pack(padx=16, pady=20)
        ctk.CTkButton(dlg, text="确定", command=dlg.destroy).pack(pady=8)


class VocabularyTab(ctk.CTkFrame):
    def __init__(self, master: ctk.CTk, db: Database, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.db = db
        self._filter_category: Optional[str] = None
        self._filter_tag: Optional[str] = None
        self._selected_id: Optional[int] = None
        self._search_query: str = ""

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sub_tabs = ctk.CTkTabview(self)
        self.sub_tabs.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self.sub_tabs.add("词库")
        self.sub_tabs.add("离线查词")

        self._build_vocab_panel(self.sub_tabs.tab("词库"))
        OfflineLookupPanel(self.sub_tabs.tab("离线查词"), db).pack(fill="both", expand=True, padx=8, pady=8)

    def _build_vocab_panel(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)

        toolbar = ctk.CTkFrame(parent, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        toolbar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(toolbar, text="词库学习", font=ctk.CTkFont(size=18, weight="bold")).grid(
            row=0, column=0, sticky="w"
        )

        self.smart_search = SmartSearchBar(
            toolbar,
            self.db,
            get_category=lambda: self._filter_category,
            get_tag=lambda: self._filter_tag,
            on_query_change=self._on_search_change,
            on_pick=self._select_from_search,
        )
        self.smart_search.grid(row=0, column=1, padx=8, sticky="ew")

        filter_row = ctk.CTkFrame(parent, fg_color="transparent")
        filter_row.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        filter_row.grid_columnconfigure(3, weight=1)

        self.filter_seg = ctk.CTkSegmentedButton(
            filter_row,
            values=["全部", "日常", "佛教", "文法"],
            command=self._on_filter,
        )
        self.filter_seg.set("全部")
        self.filter_seg.grid(row=0, column=0, padx=4)

        tag_names = ["全部标签"] + [t["name"] for t in self.db.list_tags()]
        self.tag_combo = ctk.CTkComboBox(filter_row, values=tag_names, width=160, command=self._on_tag_filter)
        self.tag_combo.set("全部标签")
        self.tag_combo.grid(row=0, column=1, padx=8)

        ctk.CTkButton(filter_row, text="标签/词包", width=90, command=self._open_tags).grid(row=0, column=2, padx=4)
        ctk.CTkButton(filter_row, text="批量导入", width=90, command=self._batch_import).grid(row=0, column=4, padx=4)
        ctk.CTkButton(filter_row, text="添加", width=70, command=self._add_vocab).grid(row=0, column=5, padx=4)
        ctk.CTkButton(filter_row, text="复习", width=70, command=self._open_review).grid(row=0, column=6, padx=4)

        self.scroll = ctk.CTkScrollableFrame(parent, label_text="词汇列表")
        self.scroll.grid(row=2, column=0, sticky="nsew", padx=8, pady=8)
        self.scroll.grid_columnconfigure(0, weight=1)

        detail = ctk.CTkFrame(parent)
        detail.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 8))
        detail.grid_columnconfigure(0, weight=1)

        self.detail_label = ctk.CTkLabel(
            detail,
            text="选择一条词汇查看详情（可在搜索框输入自动预测）",
            justify="left",
            anchor="w",
            wraplength=900,
        )
        self.detail_label.grid(row=0, column=0, padx=12, pady=12, sticky="w")

        btn_row = ctk.CTkFrame(detail, fg_color="transparent")
        btn_row.grid(row=0, column=1, padx=12, pady=12)
        ctk.CTkButton(
            btn_row,
            text="电子词典",
            width=90,
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER,
            command=self._open_detail,
        ).pack(side="left", padx=4)
        ctk.CTkButton(btn_row, text="编辑", width=80, command=self._edit_vocab).pack(side="left", padx=4)
        ctk.CTkButton(btn_row, text="标签", width=80, command=self._edit_tags).pack(side="left", padx=4)
        ctk.CTkButton(btn_row, text="删除", width=80, fg_color="#8b2e2e", hover_color="#6d2424", command=self._delete_vocab).pack(
            side="left", padx=4
        )

        self.refresh_list()

    def _on_search_change(self, q: str) -> None:
        self._search_query = q
        self.refresh_list()

    def _select_from_search(self, item: Vocabulary) -> None:
        self._search_query = item.kanji
        self.refresh_list()
        self._select(item)

    def _on_filter(self, value: str) -> None:
        mapping = {"日常": "daily", "佛教": "buddhist", "文法": "grammar"}
        self._filter_category = mapping.get(value)
        self.refresh_list()

    def _on_tag_filter(self, value: str) -> None:
        self._filter_tag = None if value == "全部标签" else value
        self.refresh_list()

    def refresh_list(self) -> None:
        for w in self.scroll.winfo_children():
            w.destroy()
        items = self.db.search_vocabulary(
            query=self._search_query,
            category=self._filter_category,
            tag_name=self._filter_tag,
        )
        if not items:
            ctk.CTkLabel(self.scroll, text="没有匹配的词汇").pack(pady=12)
            return

        for item in items:
            cat = CATEGORY_LABELS.get(item.category, item.category)
            tags = " · ".join(self.db.get_vocab_tag_names(item.id)[:4])
            tail = f" [{tags}]" if tags else ""
            text = f"{item.kanji}  【{item.reading}】  ({cat})  {item.meaning_zh}{tail}"
            btn = ctk.CTkButton(
                self.scroll,
                text=text,
                anchor="w",
                fg_color="transparent",
                text_color=("gray10", "gray90"),
                hover_color=("gray80", "gray25"),
                command=lambda v=item: self._select(v),
            )
            btn.pack(fill="x", pady=2)

    def _select(self, item: Vocabulary) -> None:
        self._selected_id = item.id
        cat = CATEGORY_LABELS.get(item.category, item.category)
        tags = ", ".join(self.db.get_vocab_tag_names(item.id)) or "（无）"
        meaning_line = item.meaning_zh if item.meaning_zh else "（未填写）"
        detail_hint = ""
        if item.detail_zh:
            snippet = item.detail_zh.replace("\n", " ")[:120]
            detail_hint = f"\n详解：{snippet}…"
        body = (
            f"【{item.kanji}】  {item.reading}\n"
            f"分区：{cat}\n"
            f"标签：{tags}\n"
            f"释义：{meaning_line}\n"
            f"例句：{item.example_ja or '（无）'}{detail_hint}"
        )
        self.detail_label.configure(text=body)

    def _save_vocab_data(self, data: dict[str, str], vocab_id: Optional[int] = None) -> int:
        from utils.vocab_save import save_vocab_record

        return save_vocab_record(self.db, dict(data), vocab_id=vocab_id, use_cache=True)

    def open_add_dialog(self, *, enrich_default: bool = False) -> None:
        self._add_vocab(enrich_default=enrich_default)

    def _add_vocab(self, *, enrich_default: bool = False) -> None:
        def on_save(data: dict[str, str]) -> None:
            try:
                vid = self._save_vocab_data(data)
                self._selected_id = vid
                self._reload_tag_combo()
                self.refresh_list()
                vocab = self.db.get_vocabulary(vid)
                if vocab:
                    self._select(vocab)
            except (ValueError, sqlite3.Error) as e:
                self._toast(str(e))

        VocabEditDialog(
            self,
            "添加词汇",
            None,
            self.db,
            on_save,
            auto_enrich=enrich_default,
        )

    def _open_detail(self) -> None:
        if self._selected_id is None:
            self._toast("请先选择一条词汇")
            return
        VocabDetailDialog(
            self.winfo_toplevel(),
            self.db,
            self._selected_id,
            on_vocab_changed=self.refresh_list,
        )

    def _edit_vocab(self) -> None:
        if self._selected_id is None:
            self._toast("请先选择一条词汇")
            return
        vocab = self.db.get_vocabulary(self._selected_id)
        if not vocab:
            self._toast("词汇不存在")
            return

        def on_save(data: dict[str, str]) -> None:
            try:
                self._save_vocab_data(data, vocab.id)
                self._reload_tag_combo()
                self.refresh_list()
                refreshed = self.db.get_vocabulary(vocab.id)
                if refreshed:
                    self._select(refreshed)
            except ValueError as e:
                self._toast(str(e))

        VocabEditDialog(self, "编辑词汇", vocab, self.db, on_save)

    def _edit_tags(self) -> None:
        if self._selected_id is None:
            self._toast("请先选择一条词汇")
            return
        TagPacksDialog(
            self.winfo_toplevel(),
            self.db,
            vocab_id=self._selected_id,
            on_done=lambda: (self._reload_tag_combo(), self.refresh_list()),
        )

    def _open_tags(self) -> None:
        TagPacksDialog(
            self.winfo_toplevel(),
            self.db,
            on_done=self._reload_tag_combo,
        )

    def _reload_tag_combo(self) -> None:
        tag_names = ["全部标签"] + [t["name"] for t in self.db.list_tags()]
        current = self.tag_combo.get()
        self.tag_combo.configure(values=tag_names)
        self.tag_combo.set(current if current in tag_names else "全部标签")

    def _delete_vocab(self) -> None:
        if self._selected_id is None:
            self._toast("请先选择一条词汇")
            return
        try:
            self.db.delete_vocabulary(self._selected_id)
            self._selected_id = None
            self.detail_label.configure(text="选择一条词汇查看详情")
            self.refresh_list()
        except Exception as e:
            self._toast(f"删除失败：{e}")

    def _open_review(self) -> None:
        ReviewDialog(
            self.winfo_toplevel(),
            self.db,
            category=self._filter_category,
            on_close_refresh=self.refresh_list,
        )

    def _batch_import(self) -> None:
        BatchImportDialog(self.winfo_toplevel(), self.db, on_done=self.refresh_list)

    def _toast(self, message: str) -> None:
        top = ctk.CTkToplevel(self)
        top.title("提示")
        top.geometry("360x100")
        ctk.CTkLabel(top, text=message, wraplength=320).pack(padx=16, pady=20)
        ctk.CTkButton(top, text="确定", command=top.destroy).pack()