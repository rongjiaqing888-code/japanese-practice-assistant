"""Kana pitch-accent polyline (high/low) plus play button."""

from __future__ import annotations

import threading
from typing import Any, Optional

import tkinter as tk
import customtkinter as ctk

from api.speech import speak
from ui import theme


class PitchAccentView(ctk.CTkFrame):
    def __init__(self, master: Any, data: dict[str, Any], **kwargs: Any) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.data = data
        pitch = data.get("pitch") if isinstance(data.get("pitch"), dict) else {}
        self.morae = list(pitch.get("morae") or [])
        self.pattern = list(pitch.get("pattern") or [])
        self.num = pitch.get("num")
        self.pname = str(pitch.get("pattern_name") or "")
        self._busy = False

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        self.play_btn = ctk.CTkButton(
            top,
            text="▶ 读音",
            width=88,
            height=30,
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_HOVER,
            command=self._play,
        )
        self.play_btn.pack(side="left")
        label = self.pname
        if self.num is not None:
            label = f"{self.pname}（核 {self.num}）" if self.pname else f"核 {self.num}"
        elif not label:
            label = "词典暂无声调，仍可播放合成读音"
        self.status = ctk.CTkLabel(top, text=label, text_color=theme.MUTED_TEXT, anchor="w")
        self.status.pack(side="left", padx=10)

        n = max(len(self.morae), 1)
        w = max(220, n * 36 + 24)
        self.canvas = tk.Canvas(self, width=w, height=72, bg="#f4f7fb", highlightthickness=0)
        self.canvas.pack(anchor="w", pady=(6, 2))
        self._draw()

    def _draw(self) -> None:
        c = self.canvas
        c.delete("all")
        morae = self.morae
        pat = self.pattern
        if not morae:
            c.create_text(12, 36, text="（无假名）", fill="#5a6b7d", anchor="w")
            return
        y_hi, y_lo, y_kana = 18, 40, 60
        xs = []
        for i, mora in enumerate(morae):
            x = 18 + i * 36
            xs.append(x)
            c.create_text(x, y_kana, text=mora, fill="#1d2a38", font=("Segoe UI", 13))
        if len(pat) != len(morae):
            return
        pts = []
        for i, bit in enumerate(pat):
            y = y_hi if int(bit) else y_lo
            pts.extend([xs[i], y])
        if len(pts) >= 4:
            c.create_line(*pts, fill="#3b6ea8", width=2)
        for i, bit in enumerate(pat):
            y = y_hi if int(bit) else y_lo
            c.create_oval(xs[i] - 3, y - 3, xs[i] + 3, y + 3, fill="#3b6ea8", outline="")

    def _play(self) -> None:
        if self._busy:
            return
        reading = str(self.data.get("reading") or "").strip()
        head = str(self.data.get("headword") or self.data.get("query") or "").strip()
        text = reading or head
        if not text:
            self.status.configure(text="没有可朗读的假名")
            return
        self._busy = True
        self.play_btn.configure(state="disabled", text="生成中…")

        def work() -> None:
            ok = False
            err = ""
            try:
                path = speak(text)
                ok = path is not None
            except Exception as e:
                err = str(e)
            self.after(0, lambda: self._done(ok, err))

        threading.Thread(target=work, daemon=True).start()

    def _done(self, ok: bool, err: str) -> None:
        self._busy = False
        self.play_btn.configure(state="normal", text="▶ 读音")
        if ok:
            self.status.configure(text="正在播放")
        else:
            self.status.configure(text=err[:80] if err else "朗读失败（需联网生成）")
