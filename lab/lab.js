"use strict";
const $ = id => document.getElementById(id);
const previews = [...document.querySelectorAll("[data-kind]")];
const repairBtn = $("repairBtn");
let data, original, raw = false, revision = 0, checked = -1;
const make = (tag, value) => {
  const el = document.createElement(tag);
  el.textContent = value;
  return el;
};
function status(kind, title, detail) {
  $("result").className = kind;
  $("result").replaceChildren(make("b", title), make("div", detail));
}
function invalidate() {
  revision++;
  checked = -1;
  previews.forEach(btn => btn.disabled = true);
  if (repairBtn) repairBtn.disabled = true;
  for (const id of ["summary-groups", "findings", "stats", "duration", "plan-out"]) $(id).replaceChildren();
  status("", "Kontrol bekliyor", "Güncel metni kontrol etmek için Kontrol et’e basın.");
}
function readOptions() {
  return {
    font_size: parseFloat($("opt-font").value) || 13,
    line_spacing: parseFloat($("opt-line").value) || 1.8,
    answer_lines: parseInt($("opt-lines").value, 10) || 5,
    copies: parseInt($("opt-copies").value, 10) || 1,
    duplex: $("opt-duplex").checked,
  };
}
function field(name, value, save, rows = 1) {
  const label = make("label", name);
  const input = document.createElement(rows === 1 ? "input" : "textarea");
  if (rows !== 1) input.rows = rows;
  input.value = value ?? "";
  input.oninput = () => {save(input.value); invalidate()};
  label.append(input);
  $("fields").append(label);
}
function mode(json) {
  raw = json;
  $("fields").hidden = json;
  $("raw").hidden = !json;
  $("formTab").setAttribute("aria-pressed", !json);
  $("jsonTab").setAttribute("aria-pressed", json);
  if (raw) {
    for (const id of ["activity", "context"]) $(id).value = JSON.stringify(data[id], null, 2);
    return;
  }
  $("fields").replaceChildren();
  const {activity:a,context:c} = data;
  for (const [key,text] of Object.entries(c.sources))
    field("Kaynak metin · " + key, text, v => c.sources[key] = v, 2);
  field("Öğrenme hedefi", c.goal, v => c.goal = v);
  field("Korunan değerler · noktalı virgülle ayırın", (c.protected || []).join("; "), v => c.protected = v.split(";").map(x=>x.trim()).filter(Boolean));
  field("Uyarlanmış metin", a.adapted_text, v => a.adapted_text = v, 2);
  field("Yönerge", a.instruction, v => a.instruction = v, 2);
  for (const q of a.questions) {
    field("Soru · " + q.id, q.prompt, v => q.prompt = v, 3);
    field("İpucu · " + q.id, q.hint, v => q.hint = v || null);
    field("Öğretmen yanıtı · " + q.id, a.answers[q.id], v => a.answers[q.id] = v, 2);
  }
}
function payload() {
  if (!raw) return data;
  try {
    return {context:JSON.parse($("context").value), activity:JSON.parse($("activity").value)};
  } catch {throw Error("JSON biçimini kontrol edin. Tırnak, virgül veya parantez eksik olabilir.")}
}
async function post(kind, value) {
  const res = await fetch("/"+kind,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(value)});
  if (!res.ok) throw Error((await res.json()).error || "İstek reddedildi.");
  return res;
}
function metrics(m) {
  if (!m.source) return;
  const table = document.createElement("table");
  const comp = m.comparison;
  const rows = [
    ["", "Dil analizi", null, null],
    ["words", "Sözcük", m.source.words, m.adapted?.words],
    ["sentences", "Cümle", m.source.sentences, m.adapted?.sentences],
    ["avg_sentence_words", "Sözcük / cümle", m.source.avg_sentence_words, m.adapted?.avg_sentence_words],
    ["score", "Ateşman", m.source.score, m.adapted?.score],
  ];
  if (comp && comp.source && comp.adapted) {
    rows.push(["max_sentence_words", "En uzun cümle", comp.source.max_sentence_words, comp.adapted.max_sentence_words]);
    rows.push(["long_sentences", "Uzun cümle (>15)", comp.source.long_sentences, comp.adapted.long_sentences]);
    rows.push(["long_word_ratio", "Uzun sözcük (%)",
      comp.source.long_word_ratio != null ? Math.round(comp.source.long_word_ratio * 100) : null,
      comp.adapted.long_word_ratio != null ? Math.round(comp.adapted.long_word_ratio * 100) : null]);
  }
  for (const [key, label, srcVal, adpVal] of rows) {
    const tr = document.createElement("tr");
    const vals = key ? [label, srcVal?.toLocaleString("tr-TR") ?? "—", adpVal?.toLocaleString("tr-TR") ?? "—"] : [label, "Kaynak", "Etkinlik"];
    vals.forEach(v => tr.append(make(key ? "td" : "th", v)));
    table.append(tr);
  }
  $("stats").append(table);
  if (comp && Array.isArray(comp.notes)) {
    for (const note of comp.notes) $("stats").append(make("small", note));
  }
  $("stats").append(make("small", "Ateşman yalnızca uygun Türkçe düz yazıda hesaplanır."));
}
function show(r) {
  const blocked = r.issues.filter(i=>i.severity==="BLOCKED").length;
  const count = r.issues.length - blocked;
  const summaryText = r.summary?.text || (r.issues.length ? blocked+" engel · "+count+" inceleme" : "Otomatik kontrolde bulgu yok. Son karar öğretmene ait.");
  status(r.status, {READY:"✓  Onaya hazır",REVIEW:"Öğretmen incelemesi gerekli",BLOCKED:"Çıktı engellendi"}[r.status], summaryText);
  if (r.summary && Array.isArray(r.summary.groups)) {
    for (const g of r.summary.groups) {
      const chip = make("span", (g.status==="passed"?"✓ ":g.status==="blocked"?"✕ ":"! ")+g.label);
      chip.className = "chip " + g.status;
      chip.title = g.blocked + " engel, " + g.review + " inceleme";
      $("summary-groups").append(chip);
    }
  }
  for (const i of r.issues) {
    const el = document.createElement("article");
    el.append(make("small",[i.severity==="BLOCKED"?"Engel":"İnceleme",i.source_id,i.source_line && "Satır "+i.source_line,i.path].filter(Boolean).join(" · ")),
      make("b",i.message),make("p",i.suggestion));
    if (i.expected || i.source) el.append(make("p","Beklenen / kaynak · "+(i.expected || i.source).slice(0,300)));
    if (i.actual) el.append(make("p","İçerik · "+i.actual.slice(0,300)));
    $("findings").append(el);
  }
  metrics(r.readability);
  checked = revision;
  if (!blocked) {
    previews.forEach(btn=>btn.disabled=false);
  } else if (repairBtn) {
    repairBtn.disabled = false;
  }
}
function fail(err) {
  invalidate();
  status("BLOCKED","İşlem tamamlanamadı",err.message);
}
async function check(form=false) {
  invalidate();
  const id = revision;
  try {
    const value = payload(), start = performance.now();
    const r = await (await post("check", value)).json();
    if (id !== revision) return;
    $("duration").textContent = Math.round(performance.now()-start)+" ms";
    if (form && !r.issues.some(i=>i.code==="SCHEMA")) { data=value; mode(false); }
    show(r);
  } catch(err) { if (id===revision) fail(err) }
}
function load() {
  data = structuredClone(original);
  const a = data.activity, choice = $("sample").value;
  if (choice==="number") a.questions[0].prompt=a.questions[0].prompt.replace("45","54");
  if (choice==="key") a.answers.q1="İkinci hafta, 14 kitap fazla.";
  if (choice==="goal") a.questions[0].prompt="Haftalara göre kitap sayılarını listele.";
  mode(false);
  check();
}
$("jsonTab").onclick = () => {if (!raw) mode(true)};
$("formTab").onclick = () => {if (raw) check(true)};
$("raw").oninput = invalidate;
$("reset").onclick = () => { $("sample").value="ok"; load() };
$("sample").onchange = load;
$("check").onclick = async () => {
  await check();
  if (innerWidth < 791) $("result").scrollIntoView({block:"center"});
};
$("close").onclick = () => document.querySelector("dialog").close();
for (const btn of previews) btn.onclick = async () => {
  const id = revision;
  if (checked !== id) return;
  const kind = btn.dataset.kind;
  try {
    const res = await post(kind, {...payload(), options: readOptions()});
    if (kind === "plan") {
      const p = await res.json();
      if (revision !== id) return;
      const modeLabel = p.duplex ? "çift yön" : "tek yön";
      $("plan-out").replaceChildren(make("small", p.total_pages + " sayfa · " + p.sheets + " yaprak (" + modeLabel + ")"));
    } else if (kind==="board") {
      const b=await res.json();
      if (revision!==id) return;
      const el=$("board");
      el.replaceChildren(make("small","Onaysız · Tahta önizlemesi"),make("h2",b.title),make("p",b.instruction),make("p",b.adapted_text));
      for (const q of b.questions) {
        el.append(make("p",q.number+". "+q.prompt));
        if(q.hint) el.append(make("small",q.hint));
      }
      document.querySelector("dialog").showModal();
    } else {
      const blob = await res.blob();
      if (revision!==id) return;
      const link = document.createElement("a");
      link.href=URL.createObjectURL(blob);
      link.download="PAYDA-onaysiz-"+kind+".pdf";
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),60000);
    }
  } catch(err) {if (revision===id) fail(err)}
};
repairBtn.onclick = async () => {
  const id = revision;
  if (checked !== id) return;
  try {
    const res = await post("repair", {...payload(), options: readOptions()});
    const req = await res.json();
    if (revision !== id) return;
    const pre = document.createElement("pre");
    pre.className = "repair-pre";
    pre.textContent = JSON.stringify(req, null, 2);
    $("board").replaceChildren(make("small", "Hedefli AI düzeltme paketi (Talha sözleşmesi)"), make("h2", "repair_request"), pre);
    document.querySelector("dialog").showModal();
  } catch(err) {if (revision===id) fail(err)}
};
invalidate();
fetch("/sample").then(res=>res.json()).then(x=>{original=x;load()}).catch(fail);
