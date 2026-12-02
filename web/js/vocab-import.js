import { suggestTags } from "./tags.js";

const KANA_RE = /^[\u3040-\u309F\u30A0-\u30FFー・\s]+$/;
const SECTION_RE = /(日常(?:词库|用语)|佛教(?:词库|用语)|文法(?:词库|用语)?)\s*[:：]/gi;
const INTENT_RE = /(存入.{0,6}词库|导入词库|批量.{0,4}词|添加到词库)/i;

export function shouldTryImport(text) {
  const t = text.trim();
  if (!t) return false;
  if (INTENT_RE.test(t)) return true;
  SECTION_RE.lastIndex = 0;
  return SECTION_RE.test(t);
}

function categoryFromHeader(h) {
  if (h.startsWith("日常")) return "daily";
  if (h.startsWith("文法")) return "grammar";
  return "buddhist";
}

function isKana(s) {
  return KANA_RE.test(s.trim());
}

function parseChunk(chunk, category) {
  chunk = chunk.trim().replace(/^[・\-*]\s*/, "");
  if (!chunk) return null;
  const parts = chunk.split(/[、,，]/).map((p) => p.trim()).filter(Boolean);
  if (parts.length < 2) return { error: `无法解析：${chunk.slice(0, 40)}` };
  const kanji = parts[0];
  const reading = parts[1];
  const meaning_zh = parts.length >= 3 ? parts.slice(2).join("，") : "";
  if (!isKana(reading)) return { error: `读音无效：${kanji}` };
  return { entry: { kanji, reading, meaning_zh, example_ja: "", category } };
}

export function parseBulkText(text) {
  const errors = [];
  const entries = [];
  SECTION_RE.lastIndex = 0;
  const markers = [...text.matchAll(SECTION_RE)];
  if (!markers.length) {
    errors.push("未找到「日常词库/佛教词库/文法词库」分段");
    return { entries, errors };
  }
  for (let i = 0; i < markers.length; i++) {
    const m = markers[i];
    const category = categoryFromHeader(m[1]);
    const start = m.index + m[0].length;
    const end = i + 1 < markers.length ? markers[i + 1].index : text.length;
    const body = text.slice(start, end);
    const chunks = body.split(/[。；;\n]+/).map((c) => c.trim()).filter(Boolean);
    for (const chunk of chunks) {
      const r = parseChunk(chunk, category);
      if (r?.entry) entries.push(r.entry);
      else if (r?.error) errors.push(r.error);
    }
  }
  return { entries, errors };
}

export async function applyImport(entries, { findExisting, upsert }) {
  let added = 0;
  let updated = 0;
  const fails = [];
  for (const e of entries) {
    try {
      const tags = suggestTags(e);
      const existed = await findExisting(e.kanji, e.category);
      await upsert({ ...e, tags });
      if (existed) updated++;
      else added++;
    } catch (err) {
      fails.push(`${e.kanji}: ${err.message}`);
    }
  }
  return { added, updated, fails };
}