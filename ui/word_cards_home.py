"""Home screen: lookup + word cards sorted by review priority."""

from __future__ import annotations

import json
import threading
from typing import Any, Callable, Optional

import customtkinter as ctk

from api.word_lookup import lookup_word, save_lookup_to_vocab
from config.settings import AppSettings, load_settings
from database.constants import CATEGORY_LABELS
from database.db import Database, Vocabulary
from ui import theme
from ui.batch_import_dialog import BatchImportDialog
from ui.offline_lookup_panel import OfflineLookupPanel
from ui.review_dialog import ReviewDialog
from ui.tag_packs_dialog import TagPacksDialog
from ui.vocabulary_tab import VocabEditDialog
from ui.widgets.lookup_sheet import LookupResultSheet
from ui.widgets.smart_search import SmartSearchBar
from ui.win_scroll import register_scroller
from ui.windowing import present_dialog
from utils.enrich_queue import ids_missing_modules, is_running, snapshot, start as start_enrich
from utils.review_sort import bucket_title, review_bucket


class WordCardsHome(ctk.CTkFrame):
    CARD_W = 268
    CARD_H = 148
    PAGE_SIZE = 50

    def __init__(
        self,
        master: ctk.CTk,
        db: Database,
        *,
        get_settings: Optional[Callable[[], AppSettings]] = None,
        on_open_chat: Optional[Callable[[], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = db
        self.get_settings = get_settings or load_settings
        self.on_open_chat = on_open_chat
        self._filter_category: Optional[str] = None
        self._filter_tag: Optional[str] = None
        self._search_query = ""
        self._busy = False
        self._last_query = ""
        self._last_cols: Optional[int] = None
        self._resize_id: Optional[str] = None
        self._offset = 0
        self._total = 0
        self._has_more = False
        self._loading_more = False
        self._poll_id: Optional[str] = None
        self._pulse_id: Optional[str] = None
        self._entries: list[tuple[str, Optional[Vocabulary]]] = []

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_toolbar()
        self.result_sheet = LookupResultSheet(
            self,
            on_research=lambda: self._run_lookup(force=True),
            on_close=None,
        )
        self.result_sheet.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 4))
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.grid(row=2, column=0, sticky="nsew", padx=4, pady=(0, 8))
        self.scroll.grid_columnconfigure(0, weight=1)
        register_scroller(self.scroll)
        self.cards_host = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.cards_host.grid(row=0, column=0, sticky="nsew")
        self.cards_host.grid_columnconfigure(0, weight=1)

        self.bind("<Configure>", self._on_resize)
        canvas = getattr(self.scroll, "_parent_canvas", None)
        if canvas is not None:
            canvas.bind("<MouseWheel>", self._on_scroll_maybe, add="+")
            canvas.bind("<Button-4>", self._on_scroll_maybe, add="+")
            canvas.bind("<Button-5>", self._on_scroll_maybe, add="+")
        self.bind("<MouseWheel>", self._on_home_wheel, add="+")
        self.refresh()

    def _on_home_wheel(self, event: Any) -> Optional[str]:
        from ui.win_scroll import handle_wheel

        return handle_wheel(self.winfo_toplevel(), event)

    def _build_toolbar(self) -> None:
        from ui.widgets.spinner import BusySpinner

        bar = ctk.CTkFrame(self, fg_color=theme.CARD_BG, corner_radius=10)
        bar.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
        bar.grid_columnconfigure(0, weight=1)

        search_row = ctk.CTkFrame(bar, fg_color="transparent")
        search_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        search_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            search_row,
            text="词库",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=theme.ACCENT,
        ).grid(row=0, column=0, padx=(0, 10), sticky="w")
        self.smart_search = SmartSearchBar(
            search_row,
            self.db,
            get_category=lambda: self._filter_category,
            get_tag=lambda: self._filter_tag,
            on_query_change=None,
            on_pick=self._on_pick_vocab,
            on_submit=lambda _q: self._run_lookup(force=False),
        )
        self.smart_search.grid(row=0, column=1, sticky="ew")
        self.spinner = BusySpinner(search_row, size=28)
        self.spinner.grid(row=0, column=2, padx=(8, 4))
        self.go_btn = ctk.CTkButton(
            search_row,
            text="查询",
            width=72,
            height=36,
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER,
            command=lambda: self._run_lookup(force=False),
        )
        self.go_btn.grid(row=0, column=3, padx=(4, 0))

        self.lookup_bar = ctk.CTkProgressBar(bar, height=6)
        self.lookup_bar.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 4))
        self.lookup_bar.set(0)
        self.lookup_bar.grid_remove()

        filters = ctk.CTkFrame(bar, fg_color="transparent")
        filters.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 4))
        self.filter_seg = ctk.CTkSegmentedButton(
            filters,
            values=["全部", "日常", "佛教", "文法"],
            command=self._on_filter,
        )
        self.filter_seg.set("全部")
        self.filter_seg.pack(side="left", padx=(0, 8))
        tag_names = ["全部标签"] + [t["name"] for t in self.db.list_tags()]
        self.tag_combo = ctk.CTkComboBox(
            filters, values=tag_names, width=130, command=self._on_tag_filter
        )
        self.tag_combo.set("全部标签")
        self.tag_combo.pack(side="left", padx=4)
        self.status = ctk.CTkLabel(filters, text="", text_color=theme.MUTED_TEXT, anchor="w")
        self.status.pack(side="left", padx=10, fill="x", expand=True)

        actions = ctk.CTkFrame(bar, fg_color="transparent")
        actions.grid(row=3, column=0, sticky="w", padx=12, pady=(0, 10))
        ctk.CTkButton(
            actions,
            text="复习",
            width=68,
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER,
            command=self._open_review,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(actions, text="添加", width=68, command=self._add_vocab).pack(side="left", padx=4)
        self.more_btn = ctk.CTkOptionMenu(
            actions,
            values=["批量导入", "补全详解", "未复习标已复习", "下载词包", "离线查词", "标签"],
            command=self._more_action,
            width=110,
        )
        self.more_btn.set("更多")
        self.more_btn.pack(side="left", padx=6)

    def _columns_for_width(self) -> int:
        w = max(self.winfo_width(), 720)
        return max(1, min(4, w // (self.CARD_W + 20)))

    def _on_resize(self, _event: Optional[ctk.Event] = None) -> None:
        if self._resize_id:
            self.after_cancel(self._resize_id)
        self._resize_id = self.after(120, self._relayout_if_needed)

    def _relayout_if_needed(self) -> None:
        self._resize_id = None
        cols = self._columns_for_width()
        if cols == self._last_cols:
            if hasattr(self.scroll, "_sync_region"):
                self.scroll._sync_region()
            return
        if getattr(self, "_entries", None):
            self._layout_entries()

    def refresh(self) -> None:
        self._offset = 0
        self._entries = []
        self._load_page(reset=True)

    def _on_scroll_maybe(self, _event: Optional[object] = None) -> None:
        if not self._has_more or self._loading_more:
            return
        canvas = getattr(self.scroll, "_parent_canvas", None)
        if canvas is None:
            return
        try:
            _top, bottom = canvas.yview()
        except Exception:
            return
        if float(bottom) >= 0.88:
            self._load_page(reset=False)

    def _load_page(self, *, reset: bool) -> None:
        if self._loading_more:
            return
        self._loading_more = True
        if reset:
            self._offset = 0
        items, total = self.db.list_vocabulary_home_page(
            query=self._search_query,
            category=self._filter_category,
            tag_name=self._filter_tag,
            offset=self._offset,
            limit=self.PAGE_SIZE,
        )
        self._total = total
        if reset:
            for w in self.cards_host.winfo_children():
                w.destroy()
            self._entries = []
            if not items:
                ctk.CTkLabel(
                    self.cards_host,
                    text="还没有词条，点「添加」或「更多 → 批量导入」",
                    text_color=theme.MUTED_TEXT,
                ).pack(anchor="w", padx=12, pady=24)
                self._has_more = False
                self._loading_more = False
                self.status.configure(text="")
                return
        last_bucket: Optional[str] = None
        for kind, payload in reversed(self._entries):
            if kind == "header":
                last_bucket = str(payload)
                break
        for item in items:
            bucket = review_bucket(item)
            if bucket != last_bucket:
                last_bucket = bucket
                self._entries.append(("header", bucket))
            self._entries.append(("card", item))
        self._offset += len(items)
        self._has_more = self._offset < self._total
        self._layout_entries()
        extra = " · 拉到底部加载更多" if self._has_more else ""
        self.status.configure(text=f"显示 {self._offset}/{self._total}{extra}")
        self._loading_more = False

    def _layout_entries(self) -> None:
        for w in self.cards_host.winfo_children():
            w.destroy()
        if not getattr(self, "_entries", None):
            return

        cols = self._columns_for_width()
        self._last_cols = cols
        for c in range(cols):
            self.cards_host.grid_columnconfigure(c, weight=1, uniform="card_col")

        row = 0
        col = 0
        for kind, payload in self._entries:
            if kind == "header":
                assert isinstance(payload, str)
                ctk.CTkLabel(
                    self.cards_host,
                    text=bucket_title(payload),
                    font=ctk.CTkFont(size=15, weight="bold"),
                    text_color=theme.MUTED_TEXT,
                    anchor="w",
                ).grid(row=row, column=0, columnspan=cols, sticky="ew", padx=10, pady=(14, 4))
                row += 1
                col = 0
                continue

            assert isinstance(payload, Vocabulary)
            card = self._make_card(payload, review_bucket(payload))
            card.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
            col += 1
            if col >= cols:
                col = 0
                row += 1
        if col != 0:
            row += 1
        if self._has_more:
            ctk.CTkButton(
                self.cards_host,
                text="加载下 50 个",
                width=140,
                fg_color="transparent",
                border_width=1,
                border_color=theme.BORDER,
                text_color=theme.ACCENT,
                command=lambda: self._load_page(reset=False),
            ).grid(row=row, column=0, columnspan=cols, pady=12)

    def _make_card(self, item: Vocabulary, bucket: str) -> ctk.CTkFrame:
        cat = CATEGORY_LABELS.get(item.category, item.category)
        meaning = item.meaning_zh or "（待补全释义）"
        if len(meaning) > 42:
            meaning = meaning[:40] + "…"

        if bucket == "recent":
            border_c = ("#7eb8e8", "#7eb8e8")
            badge_text = "刚复习"
            badge_fg = ("#d4e8f8", "#d4e8f8")
        elif bucket == "due":
            border_c = ("#e8b86d", "#e8b86d")
            badge_text = "待复习"
            badge_fg = ("#fce8cc", "#fce8cc")
        else:
            border_c = theme.BORDER
            badge_text = cat
            badge_fg = theme.TERM_CHIP

        card = ctk.CTkFrame(
            self.cards_host,
            width=self.CARD_W,
            height=self.CARD_H,
            fg_color=theme.CARD_BG,
            corner_radius=12,
            border_width=1,
            border_color=border_c,
        )
        card.grid_propagate(False)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=14, pady=12)

        head = ctk.CTkFrame(inner, fg_color="transparent")
        head.pack(fill="x")
        ctk.CTkLabel(
            head,
            text=item.kanji,
            font=ctk.CTkFont(size=24, weight="bold"),
            anchor="w",
        ).pack(side="left")
        ctk.CTkLabel(
            head,
            text=badge_text,
            font=ctk.CTkFont(size=11),
            fg_color=badge_fg,
            corner_radius=6,
            padx=8,
            pady=2,
        ).pack(side="right")

        ctk.CTkLabel(
            inner,
            text=item.reading,
            font=ctk.CTkFont(size=14),
            text_color=theme.ACCENT,
            anchor="w",
        ).pack(anchor="w", pady=(4, 0))

        ctk.CTkLabel(
            inner,
            text=meaning,
            font=ctk.CTkFont(size=13),
            text_color=theme.MUTED_TEXT,
            anchor="w",
            justify="left",
            wraplength=self.CARD_W - 36,
        ).pack(anchor="w", pady=(6, 0))

        def open_card(_e: Optional[object] = None, v: Vocabulary = item) -> None:
            self._on_pick_vocab(v)

        for w in (card, inner, head):
            w.bind("<Button-1>", open_card)
        for child in inner.winfo_children():
            if isinstance(child, ctk.CTkLabel):
                child.bind("<Button-1>", open_card)
        return card

    def _open_vocab(self, item: Vocabulary) -> None:
        self._on_pick_vocab(item)

    def _stub_from_vocab(self, item: Vocabulary) -> dict[str, Any]:
        examples = []
        if (item.example_ja or "").strip():
            examples.append({"ja": item.example_ja, "zh": "", "source": ""})
        data: dict[str, Any] = {
            "ok": True,
            "from_memory": True,
            "engine": "memory",
            "query": item.kanji,
            "headword": item.kanji,
            "reading": item.reading,
            "meaning_zh": item.meaning_zh,
            "examples": examples,
            "modules": {
                "reading": True,
                "meaning": bool(item.meaning_zh),
                "audio": True,
                "examples": bool(examples),
                "loanword": False,
                "frequency": False,
                "scenes": False,
                "grammar": item.category == "grammar",
            },
        }
        try:
            from api.pitch import attach_pitch

            attach_pitch(data)
        except Exception:
            pass
        return data

    def _on_pick_vocab(self, item: Vocabulary) -> None:
        self._last_query = item.kanji
        try:
            self.smart_search.set_query(item.kanji)
        except Exception:
            pass
        data = self._memory_payload(item) or self._stub_from_vocab(item)
        data["modules"] = data.get("modules") or {}
        data["modules"]["audio"] = True
        data["modules"]["reading"] = True
        self.status.configure(text="模块详解")
        self.result_sheet.show(data)
        if not (item.lookup_json or "").strip():
            self._run_lookup(force=False)

    def _memory_payload(self, item: Vocabulary) -> Optional[dict[str, Any]]:
        raw = (item.lookup_json or "").strip()
        parsed: Optional[dict[str, Any]] = None
        if raw:
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, dict):
                    parsed = loaded
            except json.JSONDecodeError:
                parsed = None
        if parsed is None:
            hit = self.db.find_memory_lookup(item.kanji)
            if hit:
                _v, parsed = hit
        if not parsed:
            return None
        parsed["ok"] = True
        parsed["from_memory"] = True
        parsed["engine"] = parsed.get("engine") or "memory"
        try:
            from api.pitch import attach_pitch

            attach_pitch(parsed)
        except Exception:
            pass
        return parsed

    def _run_lookup(self, *, force: bool = False) -> None:
        q = self.smart_search.get_query().strip() or self._last_query
        if not q:
            self.status.configure(text="请先输入要查的词")
            return
        if self._busy:
            return
        self._last_query = q
        self._set_lookup_busy(True, "正在检索…" if force else "词库中查找…")
        settings = self.get_settings()

        def work() -> None:
            try:
                result = lookup_word(q, db=self.db, settings=settings, force=force)
                if result.get("ok") and not result.get("from_memory"):
                    try:
                        save_lookup_to_vocab(self.db, result)
                        result["saved"] = True
                    except Exception as e:
                        result["saved"] = False
                        result["engine_note"] = f"入库失败：{e}"
                elif result.get("from_memory"):
                    result["saved"] = True
            except Exception as e:
                result = {"ok": False, "error": str(e)}
            self.after(0, lambda: self._on_lookup_result(result))

        threading.Thread(target=work, daemon=True).start()

    def _set_lookup_busy(self, busy: bool, message: str = "") -> None:
        self._busy = busy
        if busy:
            self.go_btn.configure(state="disabled")
            self.status.configure(text=message or "检索中…")
            try:
                self.spinner.start()
                self.lookup_bar.grid()
                self.lookup_bar.set(0.2)
                self._pulse_lookup()
            except Exception:
                pass
            return
        self.go_btn.configure(state="normal")
        try:
            self.spinner.stop()
            if getattr(self, "_pulse_id", None):
                self.after_cancel(self._pulse_id)
            self._pulse_id = None
            self.lookup_bar.grid_remove()
        except Exception:
            pass

    def _pulse_lookup(self) -> None:
        if not self._busy:
            return
        try:
            cur = float(self.lookup_bar.get() or 0.2)
        except Exception:
            cur = 0.2
        nxt = cur + 0.08
        if nxt >= 0.92:
            nxt = 0.18
        try:
            self.lookup_bar.set(nxt)
        except Exception:
            pass
        self._pulse_id = self.after(180, self._pulse_lookup)

    def _on_lookup_result(self, result: dict[str, Any]) -> None:
        self._set_lookup_busy(False)
        if not result.get("ok"):
            self.status.configure(text=result.get("error") or result.get("engine_note") or "查询失败")
            return
        if result.get("saved"):
            self.refresh()
        if result.get("from_memory"):
            self.status.configure(text="已从词库取出")
        elif result.get("engine") == "groq":
            self.status.configure(text="全网检索完成，已记入词库")
        else:
            extra = result.get("engine_note") or ""
            self.status.configure(text=f"检索完成，已记入词库  {extra}".strip())
        self.result_sheet.show(result)

    def _on_search_change(self, q: str) -> None:
        self._search_query = q
        if not q:
            self.refresh()

    def _on_filter(self, value: str) -> None:
        mapping = {"日常": "daily", "佛教": "buddhist", "文法": "grammar"}
        self._filter_category = mapping.get(value)
        self.refresh()

    def _on_tag_filter(self, value: str) -> None:
        self._filter_tag = None if value == "全部标签" else value
        self.refresh()

    def _open_review(self) -> None:
        ReviewDialog(
            self.winfo_toplevel(),
            self.db,
            category=self._filter_category,
            on_close_refresh=self.refresh,
        )

    def _mark_unreviewed_done(self) -> None:
        n = self.db.count_never_reviewed()
        if n <= 0:
            self.status.configure(text="没有未复习的词")
            return
        dlg = ctk.CTkToplevel(self.winfo_toplevel())
        dlg.title("标为已复习")
        dlg.geometry("420x180")
        present_dialog(dlg, self.winfo_toplevel())
        ctk.CTkLabel(
            dlg,
            text=f"将 {n} 个从未复习的词标为已复习。\n不会从词库删除，只是移出「建议复习」。",
            wraplength=380,
            justify="left",
        ).pack(padx=20, pady=(20, 12))
        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=8)

        def confirm() -> None:
            updated = self.db.mark_never_reviewed_as_reviewed()
            dlg.destroy()
            self.refresh()
            self.status.configure(text=f"已将 {updated} 个词标为已复习")

        ctk.CTkButton(row, text="取消", width=90, command=dlg.destroy).pack(side="left", padx=8)
        ctk.CTkButton(
            row,
            text="确认",
            width=90,
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER,
            command=confirm,
        ).pack(side="left", padx=8)

    def _add_vocab(self) -> None:
        def on_save(data: dict[str, str]) -> None:
            vid = self._save_vocab_from_dialog(data)
            self._reload_tags()
            self.refresh()
            if vid:
                v = self.db.get_vocabulary(vid)
                if v:
                    self._open_vocab(v)

        VocabEditDialog(self, "添加词汇", None, self.db, on_save, auto_enrich=True)

    def _save_vocab_from_dialog(self, data: dict[str, str]) -> Optional[int]:
        from utils.vocab_save import save_vocab_record

        return save_vocab_record(self.db, dict(data), use_cache=True)

    def _after_import(self, ids: Optional[list[int]] = None) -> None:
        self.refresh()
        self._reload_tags()
        if ids:
            self._ask_enrich(list(ids), f"刚导入 {len(ids)} 个词，要自动补全详解和读音模块吗？")

    def _enrich_all_missing(self) -> None:
        ids = ids_missing_modules(self.db)
        if not ids:
            self.status.configure(text="词库模块都已齐全")
            return
        self._ask_enrich(ids, f"有 {len(ids)} 个词缺少详解或声调模块，要在后台补全吗？")

    def _ask_enrich(self, ids: list[int], message: str) -> None:
        if is_running():
            self.status.configure(text="已有补全任务在跑")
            return
        dlg = ctk.CTkToplevel(self.winfo_toplevel())
        dlg.title("自动补全详解")
        dlg.geometry("460x200")
        present_dialog(dlg, self.winfo_toplevel())
        ctk.CTkLabel(dlg, text=message, wraplength=400, justify="left").pack(padx=20, pady=(20, 12))
        bar = ctk.CTkProgressBar(dlg, width=380)
        bar.set(0)
        bar.pack(pady=4)
        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=12)

        def yes() -> None:
            dlg.destroy()
            self._start_enrich(ids)

        ctk.CTkButton(row, text="跳过", width=90, command=dlg.destroy).pack(side="left", padx=8)
        ctk.CTkButton(
            row, text="开始", width=90, fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER, command=yes
        ).pack(side="left", padx=8)

    def _start_enrich(self, ids: list[int]) -> None:
        if not start_enrich(self.db, ids, settings=self.get_settings()):
            self.status.configure(text="无法开始补全（可能已有任务）")
            return
        self.status.configure(text=f"后台补全 0/{len(ids)}")
        self._poll_enrich()

    def _poll_enrich(self) -> None:
        if self._poll_id:
            try:
                self.after_cancel(self._poll_id)
            except Exception:
                pass
        st = snapshot()
        total = int(st.get("total") or 0) or 1
        done = int(st.get("done") or 0)
        self.status.configure(text=str(st.get("message") or f"补全 {done}/{total}"))
        if st.get("running"):
            self._poll_id = self.after(900, self._poll_enrich)
            return
        self._poll_id = None
        self.refresh()

    def _more_action(self, choice: str) -> None:
        self.more_btn.set("更多")
        top = self.winfo_toplevel()
        if choice == "批量导入":
            BatchImportDialog(top, self.db, on_done=self._after_import)
        elif choice == "补全详解":
            self._enrich_all_missing()
        elif choice == "未复习标已复习":
            self._mark_unreviewed_done()
        elif choice == "下载词包":
            TagPacksDialog(top, self.db, on_done=self._reload_tags)
        elif choice == "离线查词":
            self._open_offline_lookup()
        elif choice == "标签":
            TagPacksDialog(top, self.db, on_done=self._reload_tags)

    def _open_offline_lookup(self) -> None:
        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title("离线查词")
        win.geometry("560x480")
        OfflineLookupPanel(win, self.db).pack(fill="both", expand=True, padx=12, pady=12)

    def _reload_tags(self) -> None:
        tag_names = ["全部标签"] + [t["name"] for t in self.db.list_tags()]
        cur = self.tag_combo.get()
        self.tag_combo.configure(values=tag_names)
        self.tag_combo.set(cur if cur in tag_names else "全部标签")