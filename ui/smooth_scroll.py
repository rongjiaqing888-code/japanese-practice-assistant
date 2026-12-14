"""Native canvas scroller that coalesces wheel events to avoid Windows tearing."""

from __future__ import annotations

import sys
import tkinter as tk
from typing import Any, Optional

import customtkinter as ctk

class SmoothScrollFrame(ctk.CTkFrame):
    """Drop-in for CTkScrollableFrame: children are packed/gridded on this frame."""

    def __init__(self, master: Any, fg_color: Any = "transparent", **kwargs: Any) -> None:
        self._host = ctk.CTkFrame(master, fg_color=fg_color)
        super().__init__(self._host, fg_color=fg_color, **kwargs)
        self._host.grid_rowconfigure(0, weight=1)
        self._host.grid_columnconfigure(0, weight=1)

        bg = "#f4f7fb"
        self._parent_canvas = tk.Canvas(
            self._host,
            highlightthickness=0,
            bd=0,
            bg=bg,
            relief="flat",
        )
        self._parent_canvas.grid(row=0, column=0, sticky="nsew")
        self._win = self._parent_canvas.create_window((0, 0), window=self, anchor="nw")
        self._parent_canvas.configure(yscrollincrement=24, xscrollincrement=24)

        self._acc = 0
        self._flush_id: Optional[str] = None
        self._settle_id: Optional[str] = None

        self.bind("<Configure>", self._on_inner_configure)
        self._parent_canvas.bind("<Configure>", self._on_canvas_configure)
        self._parent_canvas.bind("<MouseWheel>", self._on_wheel)
        self.bind("<MouseWheel>", self._on_wheel)
        if sys.platform == "darwin":
            self._parent_canvas.bind("<Button-4>", self._on_wheel)
            self._parent_canvas.bind("<Button-5>", self._on_wheel)

        self.pack = self._host.pack  # type: ignore[method-assign]
        self.grid = self._host.grid  # type: ignore[method-assign]
        self.place = self._host.place  # type: ignore[method-assign]
        self.pack_forget = self._host.pack_forget  # type: ignore[method-assign]
        self.grid_forget = self._host.grid_forget  # type: ignore[method-assign]

    def scroll_by(self, steps: int) -> None:
        if not steps:
            return
        self._acc += steps
        if self._flush_id is None:
            self._flush_id = self.after(16, self._flush)

    def _flush(self) -> None:
        self._flush_id = None
        steps = self._acc
        self._acc = 0
        if steps:
            try:
                self._parent_canvas.yview_scroll(steps, "units")
            except Exception:
                pass
        if self._settle_id:
            self.after_cancel(self._settle_id)
        self._settle_id = self.after(90, self._settle)

    def _settle(self) -> None:
        self._settle_id = None
        try:
            self._parent_canvas.update_idletasks()
            self.update_idletasks()
            self._sync_region()
        except Exception:
            pass

    def _on_wheel(self, event: Any) -> str:
        from ui.win_scroll import scroll_steps

        self.scroll_by(scroll_steps(event))
        return "break"

    def _on_inner_configure(self, _event: Any = None) -> None:
        self._sync_region()

    def _on_canvas_configure(self, event: Any) -> None:
        self._parent_canvas.itemconfigure(self._win, width=max(1, event.width))
        self._sync_region()

    def _content_height(self) -> int:
        self.update_idletasks()
        bottom = 1
        for child in self.winfo_children():
            try:
                child.update_idletasks()
                bottom = max(
                    bottom,
                    int(child.winfo_y()) + max(int(child.winfo_reqheight()), int(child.winfo_height())),
                )
            except Exception:
                continue
        return max(bottom, int(self.winfo_reqheight() or 1), 1)

    def _sync_region(self) -> None:
        try:
            h = self._content_height()
            w = max(1, int(self._parent_canvas.winfo_width() or 1))
            self._parent_canvas.itemconfigure(self._win, width=w, height=h)
            self._parent_canvas.configure(scrollregion=(0, 0, w, h))
        except Exception:
            pass
