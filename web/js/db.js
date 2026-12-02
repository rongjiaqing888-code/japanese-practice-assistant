const DB_NAME = "JapanesePracticeWeb";
const DB_VER = 1;

/** @type {IDBDatabase | null} */
let db = null;

export function openDb() {
  if (db) return Promise.resolve(db);
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VER);
    req.onupgradeneeded = () => {
      const d = req.result;
      if (!d.objectStoreNames.contains("vocabulary")) {
        const vs = d.createObjectStore("vocabulary", { keyPath: "id", autoIncrement: true });
        vs.createIndex("kanji", "kanji", { unique: false });
        vs.createIndex("category", "category", { unique: false });
        vs.createIndex("kanji_category", ["kanji", "category"], { unique: true });
      }
      if (!d.objectStoreNames.contains("tags")) {
        const ts = d.createObjectStore("tags", { keyPath: "id", autoIncrement: true });
        ts.createIndex("name", "name", { unique: true });
      }
      if (!d.objectStoreNames.contains("vocab_tags")) {
        d.createObjectStore("vocab_tags", { keyPath: ["vocabId", "tagId"] });
      }
      if (!d.objectStoreNames.contains("meta")) {
        d.createObjectStore("meta", { keyPath: "key" });
      }
    };
    req.onsuccess = () => {
      db = req.result;
      resolve(db);
    };
    req.onerror = () => reject(req.error);
  });
}

function tx(store, mode = "readonly") {
  return db.transaction(store, mode).objectStore(store);
}

function reqp(request) {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

export async function seedIfEmpty(seedItems) {
  const all = await listVocabulary();
  if (all.length > 0) return;
  for (const item of seedItems) {
    await upsertVocabulary(item, { overwrite: false });
  }
}

export async function listVocabulary() {
  await openDb();
  return /** @type {Promise<any[]>} */ (reqp(tx("vocabulary").getAll()));
}

export async function findByKanjiCategory(kanji, category) {
  await openDb();
  const idx = tx("vocabulary").index("kanji_category");
  return reqp(idx.get([kanji, category]));
}

export async function upsertVocabulary(item, { overwrite = true } = {}) {
  await openDb();
  const existing = await findByKanjiCategory(item.kanji, item.category);
  const now = new Date().toISOString();
  if (existing) {
    if (!overwrite) return existing.id;
    const updated = {
      ...existing,
      reading: item.reading,
      meaning_zh: item.meaning_zh ?? "",
      example_ja: item.example_ja ?? "",
      tags: item.tags ?? existing.tags ?? [],
      updated_at: now,
    };
    await reqp(tx("vocabulary", "readwrite").put(updated));
    return existing.id;
  }
  const row = {
    kanji: item.kanji,
    reading: item.reading,
    meaning_zh: item.meaning_zh ?? "",
    example_ja: item.example_ja ?? "",
    category: item.category,
    tags: item.tags ?? [],
    created_at: now,
    updated_at: now,
  };
  const id = await reqp(tx("vocabulary", "readwrite").add(row));
  return id;
}

export async function getVocabulary(id) {
  await openDb();
  return reqp(tx("vocabulary").get(id));
}

export async function deleteVocabulary(id) {
  await openDb();
  await reqp(tx("vocabulary", "readwrite").delete(id));
}

export async function searchVocabulary({ query = "", category = "", tag = "" } = {}) {
  const q = query.trim().toLowerCase();
  let items = await listVocabulary();
  if (category) items = items.filter((v) => v.category === category);
  if (tag) items = items.filter((v) => (v.tags || []).includes(tag));
  if (q) {
    items = items.filter(
      (v) =>
        v.kanji.includes(q) ||
        v.reading.includes(q) ||
        (v.meaning_zh && v.meaning_zh.includes(q)) ||
        (v.example_ja && v.example_ja.includes(q)) ||
        v.kanji.toLowerCase().includes(q) ||
        v.reading.toLowerCase().includes(q)
    );
  }
  return items.sort((a, b) => (a.category > b.category ? -1 : 1) || a.kanji.localeCompare(b.kanji, "ja"));
}

export async function suggestVocabulary(query, opts = {}) {
  const q = query.trim();
  if (!q) return [];
  const items = await searchVocabulary({ ...opts, query: q });
  const prefix = [];
  const rest = [];
  for (const v of items) {
    if (v.kanji.startsWith(q) || v.reading.startsWith(q) || (v.meaning_zh && v.meaning_zh.startsWith(q))) {
      prefix.push(v);
    } else rest.push(v);
  }
  return [...prefix, ...rest].slice(0, 10);
}

export async function allTags() {
  const items = await listVocabulary();
  const set = new Set();
  for (const v of items) (v.tags || []).forEach((t) => set.add(t));
  return [...set].sort();
}

export async function getMeta(key) {
  await openDb();
  const row = await reqp(tx("meta").get(key));
  return row ? row.value : null;
}

export async function setMeta(key, value) {
  await openDb();
  await reqp(tx("meta", "readwrite").put({ key, value }));
}