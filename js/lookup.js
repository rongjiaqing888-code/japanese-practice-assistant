import { searchVocabulary } from "./db.js";

/** @param {any[]} buddhistDict */
export async function offlineLookup(query, buddhistDict) {
  const q = query.trim();
  if (!q) return [];
  const hits = [];
  const vocab = await searchVocabulary({ query: q });
  for (const v of vocab.slice(0, 15)) {
    hits.push({
      source: "词库",
      term: v.kanji,
      reading: v.reading,
      meaning: v.meaning_zh || "—",
      note: `分区：${v.category}；标签：${(v.tags || []).join("、") || "—"}`,
    });
  }
  const ql = q.toLowerCase();
  for (const d of buddhistDict) {
    if (
      hits.length >= 20 ||
      (!d.term.includes(q) &&
        !d.reading.includes(q) &&
        !d.meaning_zh.includes(q) &&
        !d.buddhist_note.includes(q))
    ) {
      continue;
    }
    if (hits.some((h) => h.term === d.term && h.reading === d.reading)) continue;
    hits.push({
      source: "佛教辞书",
      term: d.term,
      reading: d.reading,
      meaning: d.meaning_zh,
      note: d.buddhist_note,
    });
  }
  return hits;
}

export function formatLookup(query, hits) {
  if (!hits.length) return `未找到「${query}」`;
  return [
    `【离线查询】「${query}」共 ${hits.length} 条\n`,
    ...hits.map(
      (h, i) =>
        `${i + 1}. [${h.source}] ${h.term}（${h.reading}）\n   释义：${h.meaning}\n   注：${h.note}`
    ),
  ].join("\n");
}