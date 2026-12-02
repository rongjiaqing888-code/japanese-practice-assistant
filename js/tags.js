export function suggestTags({ kanji, reading, meaning_zh, category }) {
  const tags = [];
  const k = kanji || "";
  const m = meaning_zh || "";
  const r = reading || "";

  if (category === "buddhist") tags.push("佛学术语");
  if (category === "grammar") {
    tags.push("语法点");
    if (k.length <= 2 && "はがをにでとへより".includes(k)) tags.push("助词");
  }
  if (/寺|院|堂|塔/.test(k) || m.includes("寺")) tags.push("寺庙");
  if (/大師|上人|菩薩/.test(k) || m.includes("大师")) tags.push("人名");
  if (/経|論|律/.test(k)) tags.push("经典");
  if (/山|島|都|県|市/.test(k)) tags.push("地名");
  if (/学院|学科/.test(k)) tags.push("学院用语");
  if (r.endsWith("する") || m.includes("动词")) tags.push("动词");
  else if (category !== "grammar") tags.push("名词");

  return [...new Set(tags)];
}