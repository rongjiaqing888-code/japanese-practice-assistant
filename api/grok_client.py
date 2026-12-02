"""Grok (xAI) chat completions client with vocabulary tool support."""

from __future__ import annotations

import json
from typing import Any, Callable, Optional

import requests

from config.settings import DEFAULT_BASE_URL, DEFAULT_MODEL

VOCAB_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "add_vocabulary",
            "description": "向本地词库添加新词汇",
            "parameters": {
                "type": "object",
                "properties": {
                    "kanji": {"type": "string", "description": "汉字或词条"},
                    "reading": {"type": "string", "description": "日语读音（假名）"},
                    "meaning_zh": {"type": "string", "description": "中文释义"},
                    "example_ja": {"type": "string", "description": "日语例句"},
                    "category": {
                        "type": "string",
                        "enum": ["daily", "buddhist", "grammar"],
                        "description": "daily=日常, buddhist=佛教, grammar=文法",
                    },
                },
                "required": ["kanji", "reading", "meaning_zh", "category"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_vocabulary",
            "description": "更新已有词汇",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "description": "词汇 id"},
                    "kanji": {"type": "string"},
                    "reading": {"type": "string"},
                    "meaning_zh": {"type": "string"},
                    "example_ja": {"type": "string"},
                    "category": {"type": "string", "enum": ["daily", "buddhist", "grammar"]},
                },
                "required": ["id", "kanji", "reading", "meaning_zh", "category"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_vocabulary",
            "description": "从词库删除词汇",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "description": "词汇 id"},
                },
                "required": ["id"],
            },
        },
    },
]


class GrokClientError(Exception):
    pass


class GrokClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        timeout: int = 120,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        use_vocab_tools: bool = False,
        tool_handler: Optional[Callable[[str, dict[str, Any]], str]] = None,
        temperature: float = 0.7,
    ) -> tuple[str, list[dict[str, Any]]]:
        """
        Send chat request. If tools are used, runs up to 3 tool rounds.
        Returns (assistant_text, tool_action_log).
        """
        if not self.api_key.strip():
            raise GrokClientError("未配置 API Key，请在设置中填写 Grok API Key。")

        url = f"{self.base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if use_vocab_tools:
            payload["tools"] = VOCAB_TOOLS
            payload["tool_choice"] = "auto"

        tool_log: list[dict[str, Any]] = []
        working_messages = list(messages)

        for _ in range(4):
            try:
                resp = requests.post(
                    url,
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
            except requests.RequestException as e:
                raise GrokClientError(f"网络请求失败：{e}") from e

            if resp.status_code != 200:
                try:
                    err = resp.json()
                    msg = err.get("error", {}).get("message", resp.text)
                except ValueError:
                    msg = resp.text
                raise GrokClientError(f"API 错误 ({resp.status_code})：{msg}")

            data = resp.json()
            choice = data["choices"][0]
            message = choice["message"]

            tool_calls = message.get("tool_calls") or []
            if not tool_calls or not use_vocab_tools or not tool_handler:
                content = message.get("content") or ""
                return content.strip(), tool_log

            working_messages.append(message)
            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                raw_args = fn.get("arguments", "{}")
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except json.JSONDecodeError:
                    args = {}
                result = tool_handler(name, args)
                tool_log.append({"name": name, "args": args, "result": result})
                working_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id", ""),
                        "content": result,
                    }
                )

            payload = {
                "model": self.model,
                "messages": working_messages,
                "temperature": temperature,
                "stream": False,
                "tools": VOCAB_TOOLS,
                "tool_choice": "auto",
            }

        return "（工具调用次数过多，请重试。）", tool_log


def build_japanese_tutor_system_prompt(scene: str, vocab_summary: str, enable_vocab_tools: bool) -> str:
    scene_line = f"当前对话场景：{scene}。" if scene else ""
    tools_line = ""
    if enable_vocab_tools:
        tools_line = (
            "用户可能请你管理本地佛教/日语词库。需要增删改词时，请调用提供的函数。"
            "当前词库摘要（id 供更新/删除使用）：\n"
            f"{vocab_summary}\n"
        )
    return f"""你是一位耐心的日语老师，也是熟悉天台宗、比叡山文化的佛教日语顾问。{scene_line}

规则：
1. 主要用日语与用户练习对话，必要时用简短中文解释。
2. 当用户的日语不自然、语法有误或用词不当，必须指出问题，并给出更地道的说法与简短理由。
3. 凡出现汉字词汇，请用假名标注读音，避免中日混读；佛教用语须采用寺院/佛教语境的常见读法。
4. 鼓励用户多说，每次回复控制在适度长度。
5. {tools_line}

请保持亲切、专业。"""