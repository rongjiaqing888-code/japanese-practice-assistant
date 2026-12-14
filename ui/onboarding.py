"""First-run walkthrough for friends."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ui import theme
from ui.windowing import present_dialog

STEPS = [
    (
        "查词就是搜索框",
        "顶部输入日语词、假名或中文，回车或点「查询」。已经在词库里的词会直接取出，不会重复联网。",
    ),
    (
        "结果会自动进词库",
        "查完后释义、例句等模块会展开，这条词同时记入下面的词卡。点词卡可以再次查看。",
    ),
    (
        "复习：先看词，再揭答案",
        "点侧栏或工具栏「复习」。先回忆，再点「下一个」或触控板二指下滑出示释义；再一次才换下一词。",
    ),
    (
        "滑动翻页",
        "在词库列表上用触控板二指上下滑即可翻看词卡。Windows 与 Mac 都支持。",
    ),
]


class OnboardingDialog(ctk.CTkToplevel):
    def __init__(self, parent: ctk.CTk, on_done: Callable[[], None]) -> None:
        super().__init__(parent)
        self.on_done = on_done
        self._i = 0
        self.title("新手教程")
        self.geometry("520x340")
        self.resizable(False, False)
        self.configure(fg_color=theme.APP_BG)

        ctk.CTkLabel(
            self,
            text="欢迎使用日语修行助手",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=theme.ACCENT,
        ).pack(anchor="w", padx=24, pady=(22, 8))

        self.step_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=16, weight="bold"), anchor="w")
        self.step_label.pack(fill="x", padx=24, pady=(8, 4))
        self.body = ctk.CTkLabel(self, text="", wraplength=460, justify="left", anchor="w")
        self.body.pack(fill="x", padx=24, pady=8)
        self.progress = ctk.CTkLabel(self, text="", text_color=theme.MUTED_TEXT)
        self.progress.pack(anchor="w", padx=24, pady=(4, 0))

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=24, pady=20)
        ctk.CTkButton(row, text="跳过", width=80, fg_color="transparent", border_width=1, command=self._finish).pack(
            side="left"
        )
        self.next_btn = ctk.CTkButton(
            row, text="下一步", width=100, fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER, command=self._next
        )
        self.next_btn.pack(side="right")
        self._render()
        self.protocol("WM_DELETE_WINDOW", self._finish)
        present_dialog(self, parent)

    def _render(self) -> None:
        title, body = STEPS[self._i]
        self.step_label.configure(text=f"{self._i + 1}. {title}")
        self.body.configure(text=body)
        self.progress.configure(text=f"{self._i + 1} / {len(STEPS)}")
        self.next_btn.configure(text="开始使用" if self._i == len(STEPS) - 1 else "下一步")

    def _next(self) -> None:
        if self._i >= len(STEPS) - 1:
            self._finish()
            return
        self._i += 1
        self._render()

    def _finish(self) -> None:
        self.on_done()
        self.destroy()
