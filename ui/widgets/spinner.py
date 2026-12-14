"""Small rotating arc for in-progress lookup."""

from __future__ import annotations

from typing import Any, Optional

import tkinter as tk
import customtkinter as ctk


class BusySpinner(ctk.CTkFrame):
    def __init__(self, master: Any, size: int = 28, **kwargs: Any) -> None:
        super().__init__(master, fg_color="transparent", width=size, height=size, **kwargs)
        self._size = size
        self._angle = 0.0
        self._job: Optional[str] = None
        self.canvas = tk.Canvas(
            self, width=size, height=size, bg="#ffffff", highlightthickness=0, bd=0
        )
        self.canvas.pack()
        self.grid_propagate(False)
        self.pack_propagate(False)

    def start(self) -> None:
        if self._job:
            return
        self._tick()

    def stop(self) -> None:
        if self._job:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        self.canvas.delete("all")

    def _tick(self) -> None:
        self._angle = (self._angle + 18) % 360
        s = self._size
        pad = 4
        self.canvas.delete("all")
        self.canvas.create_oval(pad, pad, s - pad, s - pad, outline="#d7e3f2", width=3)
        extent = 90
        self.canvas.create_arc(
            pad,
            pad,
            s - pad,
            s - pad,
            start=90 - self._angle,
            extent=extent,
            style="arc",
            outline="#3b6ea8",
            width=3,
        )
        self._job = self.after(40, self._tick)
