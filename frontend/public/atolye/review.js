"use strict";

const normalizeText = (text) =>
  String(text ?? "")
    .normalize("NFC")
    .toLocaleLowerCase("tr-TR")
    .replace(/\s+/gu, " ")
    .trim();

function evidenceFor(q, previous, blocks) {
  const pages = previous.pages?.length
    ? previous.pages
    : previous.source
      ? [{ text: previous.source }]
      : [];
  if (q.source_refs == null) return [];
  if (!Array.isArray(q.source_refs)) return [null];
  return q.source_refs.map((ref) => {
    const excerpt = normalizeText(ref?.excerpt);
    if (!excerpt || typeof ref.excerpt !== "string") return null;
    if (
      blocks?.length &&
      !blocks.some(
        (b) => b.block_id === ref.block_id && b.text.includes(ref.excerpt),
      )
    )
      return null;
    const number = ref.page_number ?? ref.page;
    const matches = pages.filter(
      (p) =>
        (number == null ||
          p.number == null ||
          String(number) === String(p.number)) &&
        normalizeText(p.text).includes(excerpt),
    );
    if (!matches.length) return null;
    const p = matches[0];
    const paragraph =
      p.text
        .split(/\n\s*\n/u)
        .find((line) => normalizeText(line).includes(excerpt)) || p.text;
    return { number: matches.length === 1 ? p.number : null, paragraph, ref };
  });
}

function questionEvidence(lesson, key, previous, envelope) {
  const methods = {
    llm: "Dil modeli",
    computed: "Hesaplama",
    hybrid: "Hesaplama ve dil modeli",
    manual: "Öğretmen",
    topic: "Konu tabanlı üretim",
  };
  const q = lesson[key];
  const method =
    q.generation_method ??
    lesson.generation_method ??
    envelope.generation_method ??
    (previous.source_mode === "topic" ? "topic" : undefined);
  const label = Object.hasOwn(methods, method)
    ? methods[method]
    : "Yapay zekâ üretimi";
  const title = '<p class="origin">Üretim · ' + escapeText(label) + "</p>";
  if (previous.source_mode === "topic" && !previous.source) {
    const topicLabel = [
      previous.subject,
      previous.topic,
      previous.grade_level ? previous.grade_level + ". Sınıf" : "",
    ]
      .filter(Boolean)
      .join(" · ");
    return (
      title +
      '<details class="evidence"><summary>Konu bilgisi</summary><div class="originalEvidence"><p>Konu seçimiyle üretildi: ' +
      escapeText(topicLabel || previous.goal || "Seçilen konu") +
      "</p></div></details>"
    );
  }
  const refs = evidenceFor(q, previous, envelope.blocks);
  const chooser =
    envelope.generationId && envelope.blocks?.length
      ? '<label>Kaynak paragrafı<select name="' +
        key +
        'Source"><option value="">' +
        (refs.length ? "Mevcut alıntılar" : "Kaynak seç") +
        "</option>" +
        envelope.blocks
          .map((b, i) =>
            Array.from(b.text).length >= 3
              ? '<option value="' +
                i +
                '">' +
                escapeText(b.block_id + " · " + b.text.slice(0, 90)) +
                "</option>"
              : "",
          )
          .join("") +
        "</select></label>"
      : "";
  const body = refs.length
    ? refs
        .map((hit) => {
          if (!hit)
            return "<p>Kaynak kanıtı ders notunda doğrulanamadı. Kaynağı kontrol edip yeniden üret.</p>";
          const location = [
            hit.number != null ? "Sayfa " + hit.number : "",
            hit.ref.block_id,
          ]
            .filter(Boolean)
            .join(" · ");
          return (
            "<b>" +
            escapeText(location || "Kaynak paragrafı") +
            "</b><blockquote>" +
            escapeText(hit.paragraph) +
            "</blockquote>"
          );
        })
        .join("")
    : "<p>Bu soru için kaynak kanıtı eksik. Soruyu ders notuyla karşılaştır.</p><blockquote>" +
      escapeText(previous.source || "Kaynak bulunamadı.") +
      "</blockquote>";
  return (
    title +
    chooser +
    '<details class="evidence" ' +
    (refs.length ? "open" : "") +
    "><summary>Kaynakla karşılaştır</summary>" +
    '<div class="originalEvidence">' +
    body +
    '</div><blockquote hidden class="chosenEvidence"></blockquote>' +
    "</details>"
  );
}

function publicationChecks(form, keys, lesson, envelope, previous) {
  const panel = $("reviewFindings");
  const field = (name) => form.elements.namedItem(name);
  function references(key) {
    const choice = field(key + "Source");
    if (!choice || !choice.value || !envelope.blocks?.length)
      return lesson[key].source_refs;
    const block = envelope.blocks[Number(choice.value)];
    return [{ block_id: block.block_id, excerpt: block.text }];
  }
  for (const key of keys) {
    const choice = field(key + "Source");
    if (!choice) continue;
    choice.addEventListener("input", () => {
      const details = choice.closest("fieldset").querySelector(".evidence");
      const selected = details.querySelector(".chosenEvidence");
      details.querySelector(".originalEvidence").hidden = !!choice.value;
      selected.hidden = !choice.value;
      details.open = true;
      if (choice.value) {
        const hit = evidenceFor(
          { source_refs: references(key) },
          previous,
          envelope.blocks,
        )[0];
        selected.textContent = hit
          ? [
              hit.number != null ? "Sayfa " + hit.number : "",
              hit.ref.block_id,
              hit.ref.excerpt,
            ]
              .filter(Boolean)
              .join(" · ")
          : "Kaynak doğrulanamadı.";
      }
    });
  }
  const messages = {
    missing_source: "Kaynak bulunamadı.",
    source_not_found: "Kaynak bulunamadı.",
    irrelevant_source: "Kaynak soruyla ilgisiz.",
    missing_evidence: "Kaynak kanıtı eksik.",
    source_too_long: "Kaynak sınırı aşıldı.",
    duplicate_question: "Benzer bir soru var.",
  };
  const names = {
    prompt: "",
    correct: "correct",
    explanation: "exp",
    wrong: "0",
    wrong_tags: "Tag0",
  };
  function issue(f) {
    const parts = (
      Array.isArray(f.loc) ? f.loc.join(".") : String(f.field ?? f.path ?? "")
    ).split(/[.\[\]]+/);
    const key = keys.find((k) => [f.step, f.question, ...parts].includes(k));
    const prop = parts.find((k) => Object.hasOwn(names, k));
    const index = parts.includes("1") ? "1" : "0";
    const tag = Object.keys(lesson.misconceptions ?? {}).findIndex((id) =>
      parts.includes(id),
    );
    const tagKey = ["hint", "follow_up", "note", "ad"].find((k) =>
      parts.includes(k),
    );
    let name = key
      ? key +
        (prop === "wrong"
          ? index
          : prop === "wrong_tags"
            ? "Tag" + index
            : (names[prop] ?? ""))
      : parts.at(-1);
    if (tag >= 0 && tagKey)
      name =
        ({
          note: "tagNote",
          ad: "tagName",
          hint: "tagHint",
          follow_up: "tagFollowUp",
        }[tagKey] ?? tagKey) + tag;
    if (key && parts.includes("source_refs") && field(key + "Source"))
      name = key + "Source";
    const code = String(f.code ?? "").toLowerCase();
    const blocking =
      /^(error|block|blocked|blocking|fatal|reject)$/i.test(
        f.severity ?? f.status,
      ) || f.blocking === true;
    return {
      name,
      text: f.message || f.msg || messages[code] || String(f.code || f),
      blocking,
    };
  }
  function currentValue(f) {
    if (!f.wholeLesson) return field(f.name)?.value;
    return JSON.stringify(
      Array.from(form.elements)
        .filter((el) => el.name && !["approved", "room"].includes(el.name))
        .map((el) => el.value),
    );
  }
  const snapshot = (entry) => ({ ...entry, value: currentValue(entry) });
  const initial =
    envelope.findings ??
    envelope.validation?.findings ??
    lesson.findings ??
    lesson.validation?.findings ??
    [];
  let findings = Array.isArray(initial)
    ? initial.filter(Boolean).map(issue).map(snapshot)
    : [];
  function focus(name) {
    const control = field(name);
    if (control && !control.disabled && !control.readOnly) control.focus();
    else if (name?.startsWith("plain"))
      field(name.replace("plain", "initial"))?.focus();
    else $("editSource")?.focus();
  }
  function render() {
    const list = findings.filter((f) => f.value === currentValue(f));
    for (const reason of lesson.review_reasons ?? []) {
      const name = keys.find((k) => reason.includes(k)) ?? "initial";
      list.push({
        name,
        text: reason.replace(
          /\b(initial|plain|probe|transfer)\b/g,
          (k) => steps[k],
        ),
      });
    }
    for (const el of form.querySelectorAll(".needsReview")) {
      el.classList.remove("needsReview");
      el.removeAttribute("aria-invalid");
    }
    const topicOnly = previous.source_mode === "topic" && !previous.source;
    for (const [i, key] of keys.entries()) {
      const prompt = normalizeText(field(key).value).replace(/[\p{P}]/gu, "");
      for (const other of keys.slice(0, i)) {
        const prev = normalizeText(field(other).value).replace(/[\p{P}]/gu, "");
        if (!prompt || !prev) continue;
        const words = new Set(prompt.split(" ")),
          prior = new Set(prev.split(" "));
        const common = [...words].filter((w) => prior.has(w)).length;
        if (
          prompt === prev ||
          (key !== "plain" &&
            Math.max(words.size, prior.size) >= 6 &&
            common / Math.max(words.size, prior.size) >= 0.85)
        ) {
          list.push({
            name: key,
            blocking: prompt === prev,
            text:
              steps[other] +
              " ile benzer. Aynı beceriyi farklı bir örnekle ölçtüğünü kontrol et.",
          });
          break;
        }
      }
      const choices = [key + "correct", key + "0", key + "1"];
      const values = choices.map((n) => normalizeText(field(n).value));
      values.forEach((v, idx) => {
        if (v && values.indexOf(v) !== idx)
          list.push({
            name: choices[idx],
            text: "Seçenekler birbirinden farklı olmalı.",
            blocking: true,
          });
      });
      if (!topicOnly) {
        const refs = evidenceFor(
          { source_refs: references(key) },
          previous,
          envelope.blocks,
        );
        const sourceField =
          envelope.generationId && envelope.blocks?.length
            ? key + "Source"
            : key;
        if (!previous.source || refs.some((r) => !r))
          list.push({
            name: sourceField,
            text: "Kaynak kanıtı doğrulanamadı. Kaynak paragrafını kontrol et.",
            blocking: true,
          });
        else if (!refs.length)
          list.push({
            name: sourceField,
            blocking: !!(envelope.generationId && envelope.blocks?.length),
            text:
              envelope.generationId && envelope.blocks?.length
                ? "Kaynak kanıtı eksik. İlgili paragrafı seç."
                : "Kaynak kanıtı eksik. Ders notunu kontrol et.",
          });
      }
    }
    panel.hidden = !list.length;
    panel.replaceChildren();
    if (!list.length) return list;
    const title = document.createElement("h3");
    title.textContent = list.some((x) => x.blocking)
      ? "Yayın öncesi düzeltmeler"
      : "Öğretmen incelemesi";
    panel.append(title);
    for (const { name, text, blocking } of list) {
      const el = field(name);
      const step = el?.closest("fieldset")?.dataset.step;
      const label = el?.closest("label")?.firstChild?.textContent?.trim();
      el?.classList.add("needsReview");
      if (blocking) el?.setAttribute("aria-invalid", "true");
      const link = document.createElement("button");
      link.className = "link";
      link.type = "button";
      link.textContent = [
        blocking ? "Yayın engeli" : "İncele",
        steps[step],
        label,
        text,
      ]
        .filter(Boolean)
        .join(" · ");
      link.onclick = () => focus(name);
      panel.append(link);
    }
    return list;
  }
  form.addEventListener("input", ({ target }) => {
    if (target.name === "approved" || target.name === "room") return;
    render();
  });
  render();
  return {
    references,
    allow() {
      const stop = render().find((x) => x.blocking);
      if (stop) focus(stop.name);
      return !stop;
    },
    server(error) {
      if (error.status === 422) field("approved").checked = false;
      const match = /^(initial|plain|probe|transfer) (?:— |için )(.+)$/u.exec(
        error.message,
      );
      if (error.status === 422 && match && keys.includes(match[1])) {
        const [, step, text] = match;
        const tag = Object.keys(lesson.misconceptions ?? {}).findIndex((id) =>
          text.startsWith(id + " için ipucu"),
        );
        const name =
          tag >= 0 && field("tagHint" + tag)
            ? "tagHint" + tag
            : /kaynak|alıntı/iu.test(text) && field(step + "Source")
              ? step + "Source"
              : text.startsWith("Açıklama")
                ? step + "exp"
                : step;
        findings = [
          snapshot({ name, text, blocking: true, wholeLesson: true }),
        ];
        render();
        setTimeout(() => focus(name), 0);
      } else if (Array.isArray(error.findings) && error.findings.length) {
        findings = error.findings
          .filter(Boolean)
          .map((f) => snapshot({ ...issue(f), blocking: true }));
        render();
        field("approved").checked = false;
        setTimeout(() => focus(findings[0]?.name), 0);
      }
    },
  };
}

function outcomeReport(d) {
  const count = (n) => Number.isSafeInteger(n) && n >= 0;
  const percent = (n, total) =>
    count(n) && count(total) && total && n <= total
      ? "%" +
        ((100 * n) / total).toLocaleString("tr-TR", {
          maximumFractionDigits: 1,
        })
      : "Henüz veri yok";
  const rows = [
    ["İlk soru başarısı", percent(d.initial, d.completed)],
    ["Pekiştirme başarısı", percent(d.transfer, d.completed)],
  ];
  const o = d.outcomes;
  if (
    o &&
    [
      o.wrong_to_correct,
      o.wrong_to_wrong,
      o.correct_to_correct,
      o.correct_to_wrong,
    ].every(count)
  ) {
    rows.push(
      ["Yanlıştan doğruya", o.wrong_to_correct],
      ["Yanlıştan yanlışa", o.wrong_to_wrong],
      ["Doğrudan doğruya", o.correct_to_correct],
      ["Doğrudan yanlışa", o.correct_to_wrong],
    );
  }
  const r = d.recovery;
  if (r && typeof r === "object" && count(r.eligible) && count(r.successful))
    rows.push([
      "Destek sonrası başarı",
      r.eligible
        ? percent(r.successful, r.eligible) +
          " (" +
          r.successful +
          " / " +
          r.eligible +
          ")"
        : "Uygun oturum yok",
    ]);
  const byRoute = d.transfer_by_route ?? d.route_outcomes;
  if (byRoute)
    for (const [key, label] of Object.entries(paths)) {
      const item = byRoute[key];
      if (item != null)
        rows.push([
          label + " · pekiştirme",
          percent(
            typeof item === "number"
              ? item
              : (item.successful ?? item.transfer ?? item.correct),
            item.eligible ?? item.completed ?? item.total ?? d.routes?.[key],
          ),
        ]);
    }
  const totals = new Map();
  for (const list of Object.values(d.wrong_choices_by_step ?? {})) {
    if (!Array.isArray(list)) continue;
    for (const x of list)
      if (count(x.count) && x.count)
        totals.set(x.id, {
          ad: x.ad || x.id,
          count: (totals.get(x.id)?.count ?? 0) + x.count,
        });
  }
  const top = [...totals.values()]
    .sort((a, b) => b.count - a.count)
    .slice(0, 3);
  return (
    '<section class="results"><h3>Tamamlanan oturumlarda başarı</h3><dl>' +
    rows
      .map(
        ([label, value]) =>
          "<div><dt>" +
          escapeText(label) +
          "</dt><dd>" +
          escapeText(value) +
          "</dd></div>",
      )
      .join("") +
    "</dl>" +
    (top.length
      ? "<h3>En sık görülen olası yanılgılar</h3><p>Tüm aşamalardaki seçim sayıları</p><ol>" +
        top
          .map((t) => "<li>" + escapeText(t.ad) + " · " + t.count + "</li>")
          .join("") +
        "</ol>"
      : "") +
    "</section>"
  );
}
