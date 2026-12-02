"""Japanese conversation practice with Grok API."""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Callable, Optional

import customtkinter as ctk

from api.grok_client import GrokClient, GrokClientError, build_japanese_tutor_system_prompt
from config.settings import AppSettings
from database.db import Database
from utils.paths import get_chat_export_dir
from utils.offline_translate import format_lookup_results, offline_lookup
from utils.vocab_import_apply import try_offline_vocab_import


SCENES = [
    "自我介绍",
    "日常问候",
    "购物点餐",
    "问路",
    "学校生活",
    "寺院与参学（佛教用语）",
    "自由对话",
]


class ChatTab(ctk.CTkFrame):
    def __init__(
        self,
        master: ctk.CTk,
        db: Database,
        get_settings: Callable[[], AppSettings],
        on_vocab_changed: Optional[Callable[[], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(master, **kwargs)
        self.db = db
        self.get_settings = get_settings
        self.on_vocab_changed = on_vocab_changed
        self.session_id: Optional[int] = None
        self._sending = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=12)
        header.grid_columnconfigure(2, weight=1)

        ctk.CTkLabel(header, text="对话场景", anchor="w").grid(row=0, column=0, padx=(0, 8))
        self.scene_combo = ctk.CTkComboBox(header, values=SCENES, width=220)
        self.scene_combo.set(SCENES[0])
        self.scene_combo.grid(row=0, column=1, padx=4)

        self.vocab_tools_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            header,
            text="允许 AI 管理词库",
            variable=self.vocab_tools_var,
        ).grid(row=0, column=2, padx=12, sticky="w")

        ctk.CTkButton(header, text="新会话", width=90, command=self._new_session).grid(
            row=0, column=3, padx=4
        )
        ctk.CTkButton(header, text="保存到文件", width=100, command=self._export_session).grid(
            row=0, column=4, padx=4
        )

        self.chat_scroll = ctk.CTkScrollableFrame(self, label_text="对话记录")
        self.chat_scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=8)
        self.chat_scroll.grid_columnconfigure(0, weight=1)

        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 12))
        input_frame.grid_columnconfigure(0, weight=1)

        self.input_box = ctk.CTkTextbox(input_frame, height=90)
        self.input_box.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.input_box.bind("<Control-Return>", lambda _e: self._send())

        self.send_btn = ctk.CTkButton(input_frame, text="发送 (Ctrl+Enter)", width=140, command=self._send)
        self.send_btn.grid(row=0, column=1, sticky="ns")

        self.status_label = ctk.CTkLabel(self, text="", anchor="w", text_color="gray")
        self.status_label.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 8))

        self._new_session(silent=True)

    def _new_session(self, silent: bool = False) -> None:
        scene = self.scene_combo.get()
        title = f"{scene} · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        self.session_id = self.db.create_chat_session(title=title, scene=scene)
        for w in self.chat_scroll.winfo_children():
            w.destroy()
        if not silent:
            self._append_bubble("system", f"已开始新会话：{title}")

    def _append_bubble(self, role: str, content: str) -> None:
        if role == "user":
            fg = ("#dce8ff", "#1f3a5f")
            prefix = "你"
        elif role == "assistant":
            fg = ("#e8e8e8", "#2b2b2b")
            prefix = "Grok"
        else:
            fg = ("#fff3cd", "#4a3f1a")
            prefix = "系统"

        frame = ctk.CTkFrame(self.chat_scroll, fg_color=fg, corner_radius=8)
        frame.grid(sticky="ew", pady=6, padx=4)
        frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            frame,
            text=f"{prefix}：{content}",
            justify="left",
            anchor="w",
            wraplength=820,
        ).grid(row=0, column=0, sticky="w", padx=12, pady=10)

        self.chat_scroll.update_idletasks()

    def _export_session(self) -> None:
        if self.session_id is None:
            self._set_status("没有可保存的会话")
            return
        try:
            text = self.db.export_session_json(self.session_id)
            path = get_chat_export_dir() / f"chat_{self.session_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            path.write_text(text, encoding="utf-8")
            self._set_status(f"已保存到 {path}")
        except OSError as e:
            self._set_status(f"保存失败：{e}")

    def _set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def _send(self) -> None:
        if self._sending:
            return
        text = self.input_box.get("1.0", "end").strip()
        if not text:
            return
        if self.session_id is None:
            self._new_session(silent=True)

        self.input_box.delete("1.0", "end")
        self._append_bubble("user", text)
        self.db.add_chat_message(self.session_id, "user", text)

        if text.startswith(("查询：", "查词：", "离线查词：", "离线查询：")):
            q = text.split("：", 1)[-1].strip()
            msg = format_lookup_results(q, offline_lookup(self.db, q))
            self._append_bubble("system", msg)
            self.db.add_chat_message(self.session_id, "system", msg)
            self._set_status("离线查词完成")
            return

        handled, import_msg = try_offline_vocab_import(self.db, text)
        if handled:
            self._append_bubble("system", import_msg)
            self.db.add_chat_message(self.session_id, "system", import_msg)
            if self.on_vocab_changed:
                self.on_vocab_changed()
            self._set_status("离线词库导入完成")
            return

        settings = self.get_settings()
        if not settings.api_key.strip():
            hint = (
                "未配置 API Key，无法进行 AI 对话。\n"
                "可使用离线导入：在消息中写明「日常词库：」「佛教词库：」，"
                "每条格式为「词条、读音、释义」，或在「佛教用语学习」中点击「批量导入」。"
            )
            self._append_bubble("system", hint)
            self.db.add_chat_message(self.session_id, "system", hint)
            self._set_status("需要 API Key 或使用离线导入格式")
            return
        client = GrokClient(settings.api_key, settings.base_url, settings.model)
        scene = self.scene_combo.get()
        use_tools = self.vocab_tools_var.get()

        messages_db = self.db.get_chat_messages(self.session_id)
        vocab_summary = self.db.vocabulary_summary_text()
        system = build_japanese_tutor_system_prompt(scene, vocab_summary, use_tools)

        api_messages: list[dict[str, str]] = [{"role": "system", "content": system}]
        for m in messages_db:
            if m.role in ("user", "assistant"):
                api_messages.append({"role": m.role, "content": m.content})

        self._sending = True
        self.send_btn.configure(state="disabled")
        self._set_status("正在请求 Grok…")

        def worker() -> None:
            try:
                reply, tool_log = client.chat_completion(
                    api_messages,
                    use_vocab_tools=use_tools,
                    tool_handler=self._tool_handler,
                )
                if tool_log:
                    notes = "\n".join(
                        f"词库：{t['name']} → {t['result']}" for t in tool_log
                    )
                    self.after(0, lambda n=notes: self._append_bubble("system", n))
                    if self.on_vocab_changed:
                        self.after(0, self.on_vocab_changed)
                self.after(0, lambda r=reply: self._finish_reply(r))
            except GrokClientError as e:
                self.after(0, lambda msg=str(e): self._finish_error(msg))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_reply(self, reply: str) -> None:
        self._append_bubble("assistant", reply)
        if self.session_id is not None:
            self.db.add_chat_message(self.session_id, "assistant", reply)
        self._sending = False
        self.send_btn.configure(state="normal")
        self._set_status("就绪")

    def _finish_error(self, message: str) -> None:
        self._append_bubble("system", message)
        self._sending = False
        self.send_btn.configure(state="normal")
        self._set_status("请求失败")

    def _tool_handler(self, name: str, args: dict[str, Any]) -> str:
        try:
            if name == "add_vocabulary":
                vid = self.db.add_vocabulary(
                    args.get("kanji", ""),
                    args.get("reading", ""),
                    args.get("meaning_zh", ""),
                    args.get("example_ja", ""),
                    args.get("category", "buddhist"),
                )
                return f"已添加词汇 id={vid}"
            if name == "update_vocabulary":
                vid = int(args["id"])
                self.db.update_vocabulary(
                    vid,
                    args.get("kanji", ""),
                    args.get("reading", ""),
                    args.get("meaning_zh", ""),
                    args.get("example_ja", ""),
                    args.get("category", "buddhist"),
                )
                return f"已更新词汇 id={vid}"
            if name == "delete_vocabulary":
                vid = int(args["id"])
                self.db.delete_vocabulary(vid)
                return f"已删除词汇 id={vid}"
            return f"未知工具：{name}"
        except (KeyError, ValueError, TypeError) as e:
            return f"操作失败：{e}"