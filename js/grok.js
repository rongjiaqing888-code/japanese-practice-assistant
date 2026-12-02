const BASE = "https://api.x.ai/v1";

export async function chatCompletion({ apiKey, model, messages }) {
  if (!apiKey?.trim()) throw new Error("未配置 API Key");
  const res = await fetch(`${BASE}/chat/completions`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${apiKey}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ model, messages, stream: false, temperature: 0.7 }),
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = j.error?.message || msg;
    } catch (_) {}
    throw new Error(`API ${res.status}: ${msg}`);
  }
  const data = await res.json();
  return data.choices?.[0]?.message?.content?.trim() || "（空回复）";
}

export function buildSystemPrompt(scene) {
  return `你是一位耐心的日语老师，熟悉天台宗、比叡山佛教日语。场景：${scene}。
规则：主要用日语对话；纠正不自然表达并标假名读音；佛教词汇用寺院常用读法。必要时简短中文说明。`;
}