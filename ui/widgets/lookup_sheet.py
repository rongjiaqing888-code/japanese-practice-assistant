"""Lookup result sheet with a single ease-out height reveal."""

from __future__ import annotations

import time
import tkinter as tk
from typing import Any, Callable, Optional

import customtkinter as ctk

from ui import theme


def _ease_out_cubic(t: float) -> float:
    u = 1.0 - t
    return 1.0 - u * u * u


class FrequencyRing(ctk.CTkCanvas):
    def __init__(self, master: Any, size: int = 88, **kwargs: Any) -> None:
        super().__init__(master, width=size, height=size, bg="#ffffff", highlightthickness=0, **kwargs)
        self._size = size
        self._shown = 0.0
        self._target = 0.0
        self._anim_id: Optional[str] = None

    def set_percent(self, percent: Optional[int], *, animate: bool = True) -> None:
        try:
            self._target = float(max(0, min(100, int(percent or 0))))
        except (TypeError, ValueError):
            self._target = 0.0
        if not animate:
            self._shown = self._target
            self.redraw()
            return
        self._run_ring()

    def _run_ring(self) -> None:
        if self._anim_id:
            self.after_cancel(self._anim_id)
        start = self._shown
        dest = self._target
        t0 = time.perf_counter()
        dur = 0.55

        def tick() -> None:
            t = min(1.0, (time.perf_counter() - t0) / dur)
            self._shown = start + (dest - start) * _ease_out_cubic(t)
            self.redraw()
            if t < 1.0:
                self._anim_id = self.after(16, tick)
            else:
                self._shown = dest
                self.redraw()
                self._anim_id = None

        tick()

    def redraw(self) -> None:
        self.delete("all")
        s = self._size
        pad = 8
        self.create_oval(pad, pad, s - pad, s - pad, outline="#d7e3f2", width=10)
        if self._shown <= 0.4:
            self.create_text(s / 2, s / 2, text="—", fill="#5a6b7d", font=("Segoe UI", 16, "bold"))
            return
        extent = -360 * (self._shown / 100)
        self.create_arc(pad, pad, s - pad, s - pad, start=90, extent=extent, style="arc", outline="#3b6ea8", width=10)
        self.create_text(
            s / 2, s / 2, text=f"{int(round(self._shown))}%", fill="#2f5886", font=("Segoe UI", 15, "bold")
        )


class LookupResultSheet(ctk.CTkFrame):
    """Clipped result panel: all modules render together, then the sheet eases open."""

    def __init__(
        self,
        master: Any,
        *,
        on_research: Optional[Callable[[], None]] = None,
        on_close: Optional[Callable[[], None]] = None,
        show_toolbar: bool = True,
        **kwargs: Any,
    ) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.on_research = on_research
        self.on_close = on_close
        self.show_toolbar = show_toolbar
        self._anim_id: Optional[str] = None
        self._remeasure_id: Optional[str] = None
        self._height = 1
        self._full_h = 1
        self._wrap = 720

        self.canvas = tk.Canvas(
            self, height=1, highlightthickness=0, bd=0, bg="#f4f7fb", relief="flat"
        )
        self.canvas.pack(fill="x", expand=False)
        self.inner = ctk.CTkFrame(self.canvas, fg_color="transparent")
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.grid_columnconfigure(0, weight=1)
        self.canvas.bind("<Configure>", self._on_canvas_cfg)
        self.inner.bind("<Configure>", self._on_inner_cfg)

    def _on_canvas_cfg(self, event: Any) -> None:
        self.canvas.itemconfigure(self._win, width=max(1, event.width))
        self._sync_scrollregion()

    def _on_inner_cfg(self, _event: Any) -> None:
        width = max(1, self.canvas.winfo_width())
        self.canvas.itemconfigure(self._win, width=width)
        self._sync_scrollregion()

    def clear(self, *, animate: bool = True) -> None:
        if animate and self._height > 2:
            self._animate_to(1, on_done=self._wipe_inner)
        else:
            self._wipe_inner()
            self._set_h(1)

    def show(self, data: dict[str, Any]) -> None:
        self._wipe_inner()
        self.canvas.yview_moveto(0)
        self.update_idletasks()
        width = max(self.winfo_width(), self.canvas.winfo_width(), 480)
        self._wrap = max(360, width - 72)
        self.canvas.itemconfigure(self._win, width=width)
        self._build(data)
        self._set_h(28)
        self._schedule_remeasure(0)
        self._schedule_remeasure(80)
        self._schedule_remeasure(220)

    def _schedule_remeasure(self, delay: int) -> None:
        self.after(delay, self._remeasure)

    def _content_height(self) -> int:
        self.inner.update_idletasks()
        h = int(self.inner.winfo_reqheight() or 0)
        try:
            bbox = self.canvas.bbox(self._win)
        except Exception:
            bbox = None
        if bbox:
            h = max(h, int(bbox[3] - bbox[1]))
        return max(h + 16, 96)

    def _remeasure(self) -> None:
        if not self.inner.winfo_exists():
            return
        full = self._content_height()
        self._full_h = full
        self._sync_scrollregion()
        if abs(full - self._height) < 8 and self._height > 40:
            return
        self._animate_to(full)

    def _sync_scrollregion(self) -> None:
        self.inner.update_idletasks()
        h = int(self.inner.winfo_reqheight() or 0)
        w = max(1, self.canvas.winfo_width())
        self.canvas.configure(scrollregion=(0, 0, w, max(h, self._height)))

    def _wipe_inner(self) -> None:
        for w in self.inner.winfo_children():
            w.destroy()

    def _set_h(self, h: int) -> None:
        self._height = max(1, int(h))
        self.canvas.configure(height=self._height)

    def _animate_to(self, dest: int, on_done: Optional[Callable[[], None]] = None) -> None:
        if self._anim_id:
            self.after_cancel(self._anim_id)
        start = float(self._height)
        end = float(max(1, dest))
        t0 = time.perf_counter()
        dur = 0.38 if abs(end - start) < 240 else 0.48

        def tick() -> None:
            t = min(1.0, (time.perf_counter() - t0) / dur)
            h = start + (end - start) * _ease_out_cubic(t)
            self._set_h(int(h))
            self._sync_scrollregion()
            if t < 1.0:
                self._anim_id = self.after(12, tick)
            else:
                self._set_h(int(end))
                self._sync_scrollregion()
                self._anim_id = None
                if on_done:
                    on_done()

        tick()

    def _build(self, data: dict[str, Any]) -> None:
        mods = data.get("modules") or {}
        head = ctk.CTkFrame(self.inner, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=8, pady=(0, 4))
        engine = data.get("engine") or ""
        if data.get("from_memory"):
            badge = "词库记忆"
        elif engine == "groq":
            badge = "全网检索"
        elif engine == "fallback":
            badge = "离线检索"
        else:
            badge = "查词"
        ctk.CTkLabel(head, text=badge, text_color=theme.ACCENT, font=ctk.CTkFont(size=12, weight="bold")).pack(
            side="left"
        )
        if data.get("engine_note"):
            ctk.CTkLabel(head, text=str(data["engine_note"])[:80], text_color=theme.MUTED_TEXT).pack(
                side="left", padx=10
            )
        if self.show_toolbar:
            if self.on_research:
                ctk.CTkButton(
                    head, text="重新检索", width=88, height=28, fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER,
                    command=self.on_research,
                ).pack(side="right", padx=(6, 0))
            ctk.CTkButton(
                head,
                text="收起",
                width=64,
                height=28,
                fg_color="transparent",
                border_width=1,
                border_color=theme.BORDER,
                text_color=theme.ACCENT,
                command=self._handle_close,
            ).pack(side="right")

        body = ctk.CTkFrame(self.inner, fg_color=theme.CARD_BG, corner_radius=16, border_width=1, border_color=theme.BORDER)
        body.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
        body.grid_columnconfigure(0, weight=1)
        row = 0

        def section(title: str) -> ctk.CTkFrame:
            nonlocal row
            box = ctk.CTkFrame(body, fg_color="transparent")
            box.grid(row=row, column=0, sticky="ew", padx=8, pady=(10, 6))
            box.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                box, text=title, font=ctk.CTkFont(size=13, weight="bold"), text_color=theme.ACCENT, anchor="w"
            ).grid(row=0, column=0, sticky="w", padx=8, pady=(0, 4))
            row += 1
            return box

        if True:
            box = section("读音")
            extra = "（由中文对到日语词条）" if data.get("translated_from_zh") else ""
            ctk.CTkLabel(
                box,
                text=f"{data.get('headword') or data.get('query') or ''}  {data.get('reading') or '（无读音）'}{extra}",
                font=ctk.CTkFont(size=22, weight="bold"),
                anchor="w",
            ).grid(row=1, column=0, sticky="w", padx=8, pady=(0, 6))
            try:
                from api.pitch import attach_pitch
                from ui.widgets.pitch_view import PitchAccentView

                attach_pitch(data)
                PitchAccentView(box, data).grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 8))
            except Exception:
                play_row = ctk.CTkFrame(box, fg_color="transparent")
                play_row.grid(row=2, column=0, sticky="w", padx=8, pady=(0, 8))

                def _play_fallback() -> None:
                    import threading

                    from api.speech import speak

                    text = str(data.get("reading") or data.get("headword") or "")

                    def work() -> None:
                        try:
                            speak(text)
                        except Exception:
                            pass

                    threading.Thread(target=work, daemon=True).start()

                ctk.CTkButton(
                    play_row,
                    text="▶ 播放读音",
                    width=110,
                    height=32,
                    fg_color=theme.ACCENT,
                    hover_color=theme.ACCENT_HOVER,
                    command=_play_fallback,
                ).pack(side="left")

        if mods.get("meaning"):
            box = section("中文释义")
            ctk.CTkLabel(
                box,
                text=data.get("meaning_zh") or "",
                wraplength=self._wrap,
                justify="left",
                anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 6))

        if mods.get("loanword"):
            box = section("外来语原词")
            ctk.CTkLabel(box, text=data.get("loanword_origin") or "", font=ctk.CTkFont(size=18), anchor="w").grid(
                row=1, column=0, sticky="w", padx=8, pady=(0, 6)
            )

        if mods.get("frequency"):
            box = section("使用频率")
            inner = ctk.CTkFrame(box, fg_color="transparent")
            inner.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 6))
            ring = FrequencyRing(inner)
            ring.pack(side="left", padx=(0, 16))
            ring.set_percent(data.get("freq_percent"))
            ctk.CTkLabel(
                inner,
                text=data.get("freq_label") or "",
                wraplength=max(280, self._wrap - 120),
                justify="left",
                anchor="w",
            ).pack(side="left", fill="x", expand=True)

        if mods.get("scenes"):
            box = section("使用场景")
            wrap = ctk.CTkFrame(box, fg_color="transparent")
            wrap.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 4))
            for item in data.get("scenes") or []:
                chip = ctk.CTkFrame(wrap, fg_color=theme.TERM_CHIP, corner_radius=10)
                chip.pack(side="left", padx=6, pady=4)
                ctk.CTkLabel(
                    chip,
                    text=f"{item.get('emoji', '')}  {item.get('label', '')}\n{item.get('note', '')}",
                    justify="left",
                    padx=10,
                    pady=8,
                ).pack()
            extra = "  ".join(x for x in (data.get("register_note"), data.get("trend_note")) if x)
            if extra:
                ctk.CTkLabel(box, text=extra, text_color=theme.MUTED_TEXT, anchor="w").grid(
                    row=2, column=0, sticky="w", padx=8, pady=(0, 6)
                )

        if mods.get("examples"):
            box = section("例句")
            examples = data.get("examples") or []
            if not examples:
                ctk.CTkLabel(box, text="未找到可核对例句", anchor="w").grid(row=1, column=0, sticky="w", padx=8)
            else:
                for i, item in enumerate(examples, start=1):
                    zh = (item.get("zh") or "").strip()
                    src = (item.get("source") or "").strip()
                    lines = [item.get("ja", ""), zh]
                    if src:
                        lines.append(f"出处：{src}")
                    ctk.CTkLabel(
                        box,
                        text="\n".join(lines),
                        justify="left",
                        anchor="w",
                        wraplength=self._wrap,
                    ).grid(row=i, column=0, sticky="ew", padx=8, pady=(0, 8))

        if mods.get("grammar") and data.get("grammar"):
            g = data["grammar"]
            box = section("语法用法")
            text = (
                f"{g.get('title', '')}\n{g.get('meaning', '')}\n"
                f"接续／用法：{g.get('usage', '')}\n场景：{g.get('scene', '')}"
            )
            ctk.CTkLabel(box, text=text, justify="left", anchor="w", wraplength=self._wrap).grid(
                row=1, column=0, sticky="ew", padx=8, pady=(0, 8)
            )

    def _handle_close(self) -> None:
        self.clear(animate=True)
        if self.on_close:
            self.on_close()
