import {
  openDb,
  seedIfEmpty,
  searchVocabulary,
  suggestVocabulary,
  upsertVocabulary,
  findByKanjiCategory,
  getVocabulary,
  deleteVocabulary,
  allTags,
  getMeta,
  setMeta,
} from "./db.js";
import { parseBulkText, shouldTryImport, applyImport } from "./vocab-import.js";
import { suggestTags } from "./tags.js";
import { chatCompletion, buildSystemPrompt } from "./grok.js";
import { offlineLookup, formatLookup } from "./lookup.js";

const CATEGORY_LABEL = { daily: "日常", buddhist: "佛教", grammar: "文法" };

let buddhistDict = [];
let chatMessages = [];
let filterCategory = "";
let filterTag = "";
let selectedId = null;
let searchQuery = "";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

function addBubble(role, content) {
  const div = document.createElement("div");
  div.className = `bubble ${role}`;
  const prefix = role === "user" ? "你" : role === "assistant" ? "Grok" : "系统";
  div.textContent = `${prefix}：${content}`;
  $("#chat-log").appendChild(div);
  $("#chat-log").scrollTop = $("#chat-log").scrollHeight;
}

async function loadSeed() {
  const [seed, dict] = await Promise.all([
    fetch("./js/seed_vocab.json").then((r) => r.json()),
    fetch("./js/buddhist_dict.json").then((r) => r.json()),
  ]);
  buddhistDict = dict;
  const withTags = seed.map((item) => ({
    ...item,
    tags: suggestTags(item),
  }));
  await seedIfEmpty(withTags);
}

function bindTabs() {
  $$(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$(".tab").forEach((b) => b.classList.remove("active"));
      $$(".panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      $(`#panel-${btn.dataset.tab}`).classList.add("active");
    });
  });
}

async function refreshVocabList() {
  const items = await searchVocabulary({
    query: searchQuery,
    category: filterCategory,
    tag: filterTag,
  });
  const ul = $("#vocab-list");
  ul.innerHTML = "";
  if (!items.length) {
    ul.innerHTML = "<li class='muted'>没有匹配词条</li>";
    return;
  }
  for (const v of items) {
    const li = document.createElement("li");
    if (v.id === selectedId) li.classList.add("selected");
    const cat = CATEGORY_LABEL[v.category] || v.category;
    li.textContent = `${v.kanji} 【${v.reading}】 (${cat}) ${v.meaning_zh || ""}`;
    li.addEventListener("click", () => showDetail(v));
    ul.appendChild(li);
  }
}

async function refreshTagFilter() {
  const tags = await allTags();
  const sel = $("#tag-filter");
  const cur = sel.value;
  sel.innerHTML = '<option value="">全部标签</option>';
  for (const t of tags) {
    const opt = document.createElement("option");
    opt.value = t;
    opt.textContent = t;
    sel.appendChild(opt);
  }
  if ([...sel.options].some((o) => o.value === cur)) sel.value = cur;
}

function showDetail(v) {
  selectedId = v.id;
  const tags = (v.tags || []).join("、") || "（无）";
  $("#vocab-detail").classList.remove("muted");
  $("#vocab-detail").textContent = `【${v.kanji}】 ${v.reading}
分区：${CATEGORY_LABEL[v.category] || v.category}
标签：${tags}
释义：${v.meaning_zh || "（未填写）"}
例句：${v.example_ja || "（无）"}`;
  refreshVocabList();
}

function bindVocab() {
  const search = $("#vocab-search");
  const suggest = $("#suggest-list");
  let timer;

  search.addEventListener("input", () => {
    clearTimeout(timer);
    searchQuery = search.value.trim();
    timer = setTimeout(async () => {
      await refreshVocabList();
      if (searchQuery.length < 1) {
        suggest.classList.add("hidden");
        return;
      }
      const items = await suggestVocabulary(searchQuery, {
        category: filterCategory,
        tag: filterTag,
      });
      suggest.innerHTML = "";
      if (!items.length) {
        suggest.classList.add("hidden");
        return;
      }
      for (const v of items) {
        const li = document.createElement("li");
        li.textContent = `${v.kanji} ${v.reading} — ${(v.meaning_zh || "").slice(0, 20)}`;
        li.addEventListener("mousedown", (e) => {
          e.preventDefault();
          search.value = v.kanji;
          searchQuery = v.kanji;
          suggest.classList.add("hidden");
          showDetail(v);
          refreshVocabList();
        });
        suggest.appendChild(li);
      }
      suggest.classList.remove("hidden");
    }, 120);
  });

  $("#cat-filter").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-cat]");
    if (!btn) return;
    $("#cat-filter button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    filterCategory = btn.dataset.cat;
    refreshVocabList();
  });

  $("#tag-filter").addEventListener("change", () => {
    filterTag = $("#tag-filter").value;
    refreshVocabList();
  });

  $("#btn-add-word").addEventListener("click", async () => {
    const kanji = prompt("汉字/词条");
    const reading = prompt("读音（假名）");
    if (!kanji || !reading) return;
    const meaning_zh = prompt("中文释义（可空）") || "";
    const category = prompt("分区 daily/buddhist/grammar", "daily") || "daily";
    const item = { kanji, reading, meaning_zh, example_ja: "", category, tags: suggestTags({ kanji, reading, meaning_zh, category }) };
    await upsertVocabulary(item);
    await refreshTagFilter();
    await refreshVocabList();
  });

  $("#btn-import").addEventListener("click", () => $("#dlg-import").showModal());
  $("#btn-do-import").addEventListener("click", async () => {
    const text = $("#import-text").value;
    const { entries, errors } = parseBulkText(text);
    const { added, updated, fails } = await applyImport(entries, {
      findExisting: findByKanjiCategory,
      upsert: (item) => upsertVocabulary(item, { overwrite: true }),
    });
    $("#import-result").textContent = `新增 ${added}，覆盖 ${updated}，失败 ${fails.length}\n${[...errors, ...fails].join("\n")}`;
    await refreshTagFilter();
    await refreshVocabList();
  });
}

async function handleChatSend() {
  const text = $("#chat-input").value.trim();
  if (!text) return;
  $("#chat-input").value = "";
  addBubble("user", text);
  chatMessages.push({ role: "user", content: text });

  if (/^(查询|查词|离线查词|离线查询)[：:]/u.test(text)) {
    const q = text.split(/[：:]/u).slice(1).join(":").trim();
    const msg = formatLookup(q, await offlineLookup(q, buddhistDict));
    addBubble("system", msg);
    return;
  }

  if (shouldTryImport(text)) {
    const { entries, errors } = parseBulkText(text);
    const { added, updated, fails } = await applyImport(entries, {
      findExisting: findByKanjiCategory,
      upsert: (item) => upsertVocabulary(item, { overwrite: true }),
    });
    const msg = `【离线词库导入】新增 ${added}，覆盖 ${updated}。\n${[...errors, ...fails].join("\n")}`;
    addBubble("system", msg);
    await refreshTagFilter();
    await refreshVocabList();
    return;
  }

  const apiKey = (await getMeta("api_key")) || "";
  const model = (await getMeta("model")) || "grok-2-latest";
  if (!apiKey) {
    addBubble("system", "未配置 API Key。可在「设置」填写，或使用「查询：词条」与词库导入格式。");
    return;
  }

  $("#btn-send").disabled = true;
  try {
    const scene = $("#chat-scene").value;
    const messages = [
      { role: "system", content: buildSystemPrompt(scene) },
      ...chatMessages.slice(-20),
    ];
    const reply = await chatCompletion({ apiKey, model, messages });
    addBubble("assistant", reply);
    chatMessages.push({ role: "assistant", content: reply });
  } catch (e) {
    addBubble("system", e.message);
  } finally {
    $("#btn-send").disabled = false;
  }
}

function bindChat() {
  $("#btn-send").addEventListener("click", handleChatSend);
  $("#chat-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      handleChatSend();
    }
  });
}

function bindLookup() {
  $("#btn-lookup").addEventListener("click", async () => {
    const q = $("#lookup-input").value.trim();
    $("#lookup-result").textContent = formatLookup(q, await offlineLookup(q, buddhistDict));
  });
}

function bindSettings() {
  $("#btn-settings").addEventListener("click", async () => {
    $("#set-api-key").value = (await getMeta("api_key")) || "";
    $("#set-model").value = (await getMeta("model")) || "grok-2-latest";
    $("#dlg-settings").showModal();
  });
  $("#btn-save-settings").addEventListener("click", async () => {
    await setMeta("api_key", $("#set-api-key").value.trim());
    await setMeta("model", $("#set-model").value.trim() || "grok-2-latest");
    $("#dlg-settings").close();
  });
}

async function init() {
  bindTabs();
  bindVocab();
  bindChat();
  bindLookup();
  bindSettings();
  await openDb();
  await loadSeed();
  await refreshTagFilter();
  await refreshVocabList();
}

init().catch((e) => alert("初始化失败：" + e.message));