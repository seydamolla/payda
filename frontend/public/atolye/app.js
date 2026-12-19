"use strict";
const $ = (id) => document.getElementById(id),
  page = $("page"),
  note = $("status");
const escapeText = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const steps = {
  initial: "İlk soru",
  plain: "Sade soru",
  probe: "Ön bilgi kontrolü",
  transfer: "Yeni örnek",
};
const paths = {
  direct: "Doğrudan uygulama",
  foundation: "Temel bilgi desteği",
  strategy: "Yöntem desteği",
  reading: "Okuma desteği",
};
function isPaired() {
  if (!["localhost", "127.0.0.1", "[::1]"].includes(location.hostname))
    return true;
  try {
    return !!sessionStorage.getItem("payda-phone");
  } catch {
    return false;
  }
}
const paired = isPaired();
let lastRoom = null;
function room() {
  if (lastRoom) return lastRoom;
  try {
    return JSON.parse(sessionStorage.getItem("payda:room"));
  } catch {
    return null;
  }
}
function remember(value) {
  lastRoom = value ? { code: value.code, key: value.key } : null;
  try {
    if (lastRoom)
      sessionStorage.setItem("payda:room", JSON.stringify(lastRoom));
    else sessionStorage.removeItem("payda:room");
  } catch {
    /* Keep the current report accessible in memory. */
  }
}
let waiting = false;
let acceptsListened = true;
async function run(action, message = "İşleniyor…") {
  if (waiting) return;
  waiting = true;
  const controls = [
    ...document.querySelectorAll(
      "button:enabled, input:enabled, textarea:enabled, select:enabled",
    ),
  ];
  controls.forEach((el) => (el.disabled = true));
  note.className = "pending";
  note.textContent = message;
  page.setAttribute("aria-busy", "true");
  try {
    await action();
    note.textContent = "";
  } catch (e) {
    note.className = "error";
    note.textContent = e.message;
  } finally {
    waiting = false;
    note.classList.remove("pending");
    page.removeAttribute("aria-busy");
    controls.forEach((el) => (el.disabled = false));
  }
}
async function request(url, options, fallback) {
  const controller = new AbortController();
  // Extended drafts require separate generation, simplification and verification calls.
  const generating =
    url.endsWith("/draft") ||
    (url.endsWith("/solo") && options.body && options.body !== "null");
  const timeout = setTimeout(
    () => controller.abort(),
    generating ? 420000 : 125000,
  );
  try {
    const headers = new Headers(options.headers);
    if (paired) {
      try {
        headers.set(
          "X-Payda-Session",
          sessionStorage.getItem("payda-phone") || "",
        );
      } catch {}
    }
    let response, data;
    try {
      response = await fetch(url, {
        ...options,
        headers,
        signal: controller.signal,
        cache: "no-store",
        mode: "same-origin",
        // WebKit sends a null Origin for a same-origin POST under no-referrer.
        // Supply only this site's root, never the path or pairing fragment.
        referrerPolicy: "same-origin",
        referrer: location.origin + "/",
      });
      data =
        response.status === 204
          ? null
          : await response.json().catch(() => null);
    } catch {
      throw Error(fallback);
    }
    if (!response.ok) {
      // Older desktop and QR servers reject extra fields before recording an answer.
      // Retry only that precise validation failure, never an ambiguous network failure.
      if (
        response.status === 422 &&
        url.endsWith("/answer") &&
        acceptsListened
      ) {
        const detail = data?.detail;
        const legacy =
          typeof detail === "string"
            ? detail.endsWith(": body.listened")
            : Array.isArray(detail) &&
              detail.length === 1 &&
              detail[0].type === "extra_forbidden" &&
              detail[0].loc?.join(".") === "body.listened";
        if (legacy) {
          acceptsListened = false;
          const body = JSON.parse(options.body);
          delete body.listened;
          return request(
            url,
            { ...options, body: JSON.stringify(body) },
            fallback,
          );
        }
      }
      if (paired && response.status === 401)
        throw Error(
          "Bağlantı süresi doldu. Bilgisayardaki QR kodu tekrar okut.",
        );
      if (url.endsWith("/join") && response.status === 404)
        throw Error(
          "Sınıf bulunamadı. Kodu kontrol et veya öğretmeninden güncel kodu iste.",
        );
      if (url.endsWith("/answer") && [404, 409].includes(response.status))
        throw Error(
          "Bu oturum kapandı veya yanıt daha önce alındı. Öğretmenine danışıp başlangıçtan güncel kodla tekrar katıl.",
        );
      if (
        url.endsWith("/publish") &&
        response.status === 422 &&
        data?.detail ===
          "Yüzde hesabını ve seçenekleri kontrol edip yeniden deneyin."
      )
        throw Error(
          data.detail +
            " Doğrudan yüzde sorularında doğru yanıtı ve iki yanlış seçeneği 40 TL gibi tutarlar halinde yaz. Sade soruyu da kontrol et.",
        );
      const detail = data?.detail;
      const err = Error(
        typeof detail === "string"
          ? detail
          : detail?.message || data?.message || fallback,
      );
      err.status = response.status;
      err.findings =
        detail?.findings ??
        data?.findings ??
        (Array.isArray(detail) ? detail : []);
      throw err;
    }
    if (data == null && response.status !== 204) throw Error(fallback);
    return data;
  } finally {
    clearTimeout(timeout);
  }
}
function api(
  path,
  body,
  headers = {},
  method = body === undefined ? "GET" : "POST",
) {
  const fallback =
    path === "answer"
      ? "Yanıtın alındığı doğrulanamadı. Seçimlerin korunuyor. Bağlantını kontrol edip Yanıtla düğmesine tekrar bas."
      : path === "draft"
        ? "Taslak alınamadı. Notların korunuyor. Bağlantıyı kontrol edip tekrar dene veya hazır örneği seç."
        : "Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar dene.";
  return request(
    "/api/v1/learn/" + path,
    {
      method,
      headers: { "Content-Type": "application/json", ...headers },
      body: JSON.stringify(body),
    },
    fallback,
  );
}
function view(title, html) {
  stopReading();
  note.textContent = "";
  page.innerHTML = `<nav><button class="link" id="back">← Başlangıç</button><b>${title}</b></nav><section class="sheet">${html}</section>`;
  $("back").onclick = home;
  scrollTo(0, 0);
}
function home() {
  workshopJob.clear();
  stopReading();
  if (paired) {
    join();
    $("back").textContent = "← Ders kaynakları";
    $("back").onclick = () => location.assign("/");
    return;
  }
  note.textContent = "";
  page.innerHTML = `<section class="hero"><div><small>ÖĞRENME ATÖLYESİ</small><h1>Aynı yanlış,<br>farklı nedenler.</h1><p>Bir soruyla başla. Ön bilgini kontrol et, sana uygun açıklamayı incele ve yeni bir örnekte tekrar dene.</p></div>
  <svg viewBox="0 0 255 205" aria-hidden="true"><path d="M32 100H60Q91 100 91 62V48Q91 23 124 23H204M60 100Q91 100 91 138V151Q91 179 124 179H205M60 100H209" fill="none" stroke="#87dccc" stroke-width="5" stroke-linecap="round"/><g fill="#a6f3d3"><circle cx="31" cy="100" r="26"/><circle cx="211" cy="23" r="22"/></g><rect x="187" y="77" width="46" height="46" rx="11" fill="#ffd16b" transform="rotate(18 210 100)"/><path d="M211 147L240 200H181Z" fill="#b2b6fa"/><path d="M20 100l8 9 15-18" stroke="#123c43" stroke-width="5" fill="none"/></svg></section><div class="grid">${[
    [
      "Öğretmen",
      "Kaynağından etkinlik hazırla, incele ve sınıfa gönder.",
      "Etkinlik hazırla",
    ],
    [
      "Öğrenci",
      "Öğretmeninin paylaştığı kodla sınıf etkinliğine katıl.",
      "Kodla katıl",
    ],
    [
      "Bireysel çalışma",
      "Sınıf kodu olmadan kendi ders notlarınla ya da hazır örnekle çalış.",
      "Çalışmaya başla",
    ],
  ]
    .map(
      ([a, b, c], i) =>
        `<button class="card" id="mode${i}"><i>0${i + 1}</i><h2>${a}</h2><p>${b}</p><b>${c} →</b></button>`,
    )
    .join("")}</div>
    ${room() ? '<button id="resume" class="alt">Son sınıf raporunu aç</button>' : ""}`;
  $("mode0").onclick = () => source(true);
  $("mode1").onclick = join;
  $("mode2").onclick = () => source(false);
  if (room()) $("resume").onclick = () => run(report);
  scrollTo(0, 0);
}
function join() {
  view(
    "Öğrenci",
    `<h2>Sınıfına katıl</h2><form><label>Etkinlik kodu<input required id="code" aria-describedby="codeHint" maxlength="12" placeholder="Ör. 2C8AF150" autocomplete="off" autocapitalize="characters" spellcheck="false"></label><p id="codeHint">Öğretmeninin verdiği 8 karakterli kodu yaz.</p><button>Başla →</button></form>`,
  );
  const field = $("code");
  field.oninput = () => {
    note.textContent = "";
    field.removeAttribute("aria-invalid");
  };
  page.querySelector("form").onsubmit = (e) => {
    e.preventDefault();
    const code = field.value.trim().toUpperCase();
    if (!/^[A-F0-9]{8}$/.test(code)) {
      field.setAttribute("aria-invalid", "true");
      field.focus();
      note.className = "error";
      note.textContent =
        "Kodu kontrol et. A ile F arasındaki harfleri ve rakamları kullanarak 8 karakter gir.";
      return;
    }
    run(
      async () => practice(await api("rooms/" + code + "/join", {})),
      "Sınıfa bağlanılıyor…",
    );
  };
}
function source(teacher, previous = {}) {
  view(
    teacher ? "Öğretmen" : "Bireysel çalışma",
    `<small>01 / KAYNAK</small><h2>Bugün ne çalışıyoruz?</h2>
    <p>Yapay zekâ ders notlarından yeni sorular üretir. Hazır yüzde örneği sabittir ve model çalıştırmaz. Kişisel bilgi içermeyen ders notları kullan.</p>
    <form>
    <label>Öğrenme hedefi<input required minlength="3" maxlength="200" id="goal" placeholder="Ör. Ardışık yüzde değişimlerini hesaplama"></label>
    <label class="upload">Dosyadan aktar<input type="file" accept=".pdf,.jpg,.jpeg,.png,.txt,.webp" id="file"><span>PDF, görsel veya TXT · En fazla 10 MB ve 5 sayfa</span></label>
    <label>Ders notu<textarea required minlength="3" rows="5" id="source" aria-describedby="count" placeholder="Ders metnini buraya yapıştır veya dosyadan aktar."></textarea></label>
    <div class="row helper"><span id="fileInfo"></span><span id="count"></span></div>
    <p id="lengthIssue" class="reportWarning" hidden role="alert"></p>
    <div class="row"><button id="createLesson">Yapay zekâ ile hazırla</button><button type="button" id="example" class="alt">Hazır yüzde örneğini kullan</button></div></form>`,
  );
  const area = $("source"),
    file = $("file"),
    goal = $("goal");
  let pages = previous.pages || [];
  const update = () => {
    const length = Array.from(area.value.trim()).length;
    $("count").textContent = length + " / 60000 karakter";
    const error =
      length > 60000
        ? "Metin uzun. İlgili bölümü seçerek 60000 karaktere kısalt."
        : length < 3
          ? "En az üç karakterlik bir ders notu gir."
          : "";
    area.setCustomValidity(error);
    $("lengthIssue").hidden = length <= 4500;
    $("lengthIssue").textContent =
      length > 60000
        ? error + " Fazla karakter sayısı " + (length - 60000) + "."
        : length > 4500
          ? "4500 karakterden uzun metinlerde ilgili bölümler yerel embedding modeliyle seçilir. Model kurulu değilse metni kısalt."
          : "";
    $("count").classList.toggle("invalid", length > 60000);
  };
  area.value = previous.source || "";
  goal.value = previous.goal || "";
  update();
  goal.oninput = () => workshopJob.clear();
  area.oninput = () => {
    workshopJob.clear();
    pages = [];
    $("fileInfo").textContent = "";
    note.textContent = "";
    update();
  };
  file.onclick = () => {
    file.value = "";
  };
  file.onchange = () => {
    const documentFile = file.files[0];
    if (!documentFile) return;

    $("fileInfo").textContent = "";
    run(async () => {
      const fd = new FormData();
      fd.append("file", documentFile);
      let data, text;
      try {
        data = await request(
          "/api/documents/extract",
          { method: "POST", body: fd },
          "Belge servisine ulaşılamadı.",
        );
        text = data.pages
          ?.map((p) => p.text)
          .join("\n\n")
          .trim();
        if (!text) throw Error("Okunabilir metin bulunamadı.");
      } catch (e) {
        file.value = "";
        throw Error(
          e.message +
            " Ders metnini elle yapıştırabilir veya başka dosya seçebilirsin.",
        );
      }
      if (
        area.value.trim() &&
        area.value.trim() !== text &&
        !confirm("Ders notu yeni dosyanın metniyle değiştirilsin mi?")
      ) {
        file.value = "";
        return;
      }
      workshopJob.clear();
      pages = data.pages.map(({ number, text }, i) => ({
        number: number ?? i + 1,
        text,
      }));
      area.value = text;
      update();
      const warnings = [
        ...new Set((data.warnings || []).map((w) => w.kind).filter(Boolean)),
      ];
      $("fileInfo").textContent =
        data.pages.length + " sayfa aktarıldı · Metni düzenleyebilirsin.";
      if (warnings.length)
        $("fileInfo").textContent +=
          " Kişisel bilgileri kontrol et (" + warnings.join(", ") + ").";
      if (!area.validity.valid) throw Error(area.validationMessage);
    }, "Belgeden ders metni çıkarılıyor…");
  };
  const fields = () => ({
    source: area.value.trim(),
    goal: goal.value.trim(),
    pages,
  });
  const go = async (body) => {
    if (!teacher)
      return practice(
        await api(
          "solo",
          body ? { source: body.source, goal: body.goal } : null,
        ),
        true,
      );
    if (body) return workshopJob.start(body);
    workshopJob.clear();
    preview(await api("example"), false, fields());
  };
  $("example").onclick = () => run(() => go(), "Hazır örnek açılıyor…");
  page.querySelector("form").onsubmit = (e) => {
    e.preventDefault();
    const body = fields();
    if (body.goal.length < 3) {
      goal.focus();
      note.className = "error";
      note.textContent = "Öğrenme hedefini en az üç karakterle yaz.";
      return;
    }
    run(
      () => go(body),
      "Model soruları hazırlıyor ve yanıtları kontrol ediyor. Bu işlem birkaç dakika sürebilir.",
    );
  };
}
function preview(lesson, ai, previous, envelope = {}) {
  const questionKeys = ["initial", "probe", "transfer"];
  if (lesson.plain) questionKeys.splice(1, 0, "plain");
  const tags = Object.entries(lesson.misconceptions ?? {});
  const input = (
    name,
    label,
    value,
    max = 520,
    optional = name.startsWith("tagHint"),
  ) =>
    `<label>${label}<textarea ${optional ? "" : "required"} maxlength="${max}" name="${name}">${escapeText(value)}</textarea></label>`;
  const editableTags =
    ai || tags.some(([, v]) => "hint" in v || "follow_up" in v);
  // Only offer extensions accepted by the server. Older lesson schemas forbid extra fields.
  const extraTagFields = (item, i, id) => {
    const offers = (key) =>
      key in item || envelope.supported_fields?.includes(key);
    const follow = offers("follow_up")
      ? input(
          "follow_up" + i,
          escapeText(id) + " · Ek kontrol sorusu",
          item.follow_up ?? "",
          520,
          true,
        )
      : "";
    const emptyHint =
      !item.hint && (offers("hint") || offers("follow_up"))
        ? input(
            "tagHint" + i,
            escapeText(id) + " · Öğrenci ipucu",
            "",
            180,
            true,
          )
        : "";
    return follow + emptyHint;
  };
  const summary = tags.length
    ? `<section class="tagSummary" aria-labelledby="tagTitle">
         <h3 id="tagTitle">Yanlış seçenek etiketleri</h3>
         <p>Bu etiketler olası yanılgılar için öğretmene öneridir. Öğrenci hakkında kesin bir tanı vermez.</p>
         ${
           editableTags
             ? tags
                 .map(
                   ([id, item], i) =>
                     input(
                       "tagName" + i,
                       escapeText(id) + " · Ad",
                       item.ad,
                       180,
                     ) +
                     extraTagFields(item, i, id) +
                     input(
                       "tagNote" + i,
                       escapeText(id) + " · Öğretmen notu",
                       item.note,
                     ) +
                     (item.hint
                       ? input(
                           "tagHint" + i,
                           escapeText(id) + " · Öğrenci ipucu",
                           item.hint,
                           180,
                         )
                       : ""),
                 )
                 .join("")
             : `<dl>${tags
                 .map(
                   ([id, item]) =>
                     `<div><dt>${escapeText(id)}</dt><dd>${escapeText(item.ad)}</dd></div>`,
                 )
                 .join("")}</dl>`
         }
         <p>Her soruda iki farklı etiket seç. Etiketsiz bir soru için iki alanı da boş bırak.</p>
       </section>`
    : "";
  function wrongOption(key, text, index) {
    const field = input(key + index, "Diğer seçenek " + (index + 1), text, 180);
    if (!tags.length) return field;
    const selected = lesson[key].wrong_tags?.[index];
    return `<div class="wrongOption">${field}
      <label>Etiket ${index + 1}
        <select name="${key}Tag${index}">
          <option value="">Etiket yok</option>
          ${tags
            .map(
              ([id, item]) =>
                `<option value="${escapeText(id)}" ${selected === id ? "selected" : ""}>${escapeText(id)} · ${escapeText(item.ad)}</option>`,
            )
            .join("")}
        </select>
      </label>
    </div>`;
  }
  view(
    "Öğretmen",
    `<small>02 / ${ai ? "YAPAY ZEKÂ TASLAĞI" : "HAZIR ÖRNEK"}</small><h2>İncele ve paylaş</h2>
  <p>Sınıf kodu bu etkinliğe özeldir. Yanıtları ve ipuçlarını yayımlamadan önce doğrula.</p>
  <button class="link" id="editSource">← Kaynağa dön</button>
  <form><label>Sınıf adı<input name="room" placeholder="Ör. 8-A" required maxlength="64"></label>
  ${input("skill", "Beceri", lesson.skill, 180)}
  ${lesson.plain ? `<p class="helper">İlk soruyu ve sade soruyu birlikte kontrol et. İkisi de aynı bilgiyi sormalı. Doğru yanıtları ve yanlış seçeneklerin etiketlerini karşılaştır.</p>` : ""}
  <p class="helper">İlk soru, takip sorusu ve yeni uygulama aynı beceriyi ölçmeli. Özellikle sözel sorularda anlamı ve istenen bilgiyi hedefle karşılaştır.</p>
  ${ai && lesson.skill === "Bir tutarın belirtilen yüzdesini hesaplama" ? '<p class="helper">Yüzde soruları kaynak tutarlarından hesaplandı. Yerel model okuma ve yanılgı önerilerini seçti.</p>' : ""}
  ${summary}
  ${questionKeys
    .map(
      (key) => `<fieldset data-step="${key}"><legend>${steps[key]}</legend>
  ${questionEvidence(lesson, key, previous, ai, envelope)}
  ${input(key, "Soru", lesson[key].prompt)}
  ${ai ? '<p class="reportWarning" role="status" hidden></p>' : ""}
  ${input(key + "correct", "Doğru cevap", lesson[key].correct, 180)}
  ${lesson[key].wrong.map((w, i) => wrongOption(key, w, i)).join("")}
  ${input(key + "exp", "Açıklama", lesson[key].explanation)}</fieldset>`,
    )
    .join("")}
  ${input("foundation", "Temel bilgi desteği", lesson.foundation)}${input("strategy", "Yöntem desteği", lesson.strategy)}
  ${lesson.reading != null || lesson.plain ? input("reading", "Okuma desteği", lesson.reading ?? "") : ""}
  <section id="reviewFindings" class="checks" hidden aria-live="polite"></section>
  <label><input type="checkbox" name="approved" required> Soruları, yanıtları ve açıklamaları kontrol ettim. Her sorunun hedef beceriyle uyumunu doğruladım.</label>
  <p class="helper" id="approvalHint" role="status"></p>
  <button>Onayla ve sınıf kodu oluştur</button></form>`,
  );
  $("editSource").onclick = () => {
    if (confirm("Taslak düzenlemeleri bırakılıp ders notuna dönülsün mü?"))
      source(true, previous);
  };
  const form = page.querySelector("form");
  // Keep the model text intact so the teacher can review and edit it.
  if (ai) {
    for (const key of questionKeys) {
      const prompt = form.elements.namedItem(key);
      const warning = prompt
        .closest("fieldset")
        .querySelector(".reportWarning");
      const review = () => {
        const extraQuestion = /[?؟][\s\S]*[?؟]/.test(prompt.value);
        const inlineChoices = /[?؟]\s*(?:\([^)]*[,;]|seçenekler\s*:)/iu.test(
          prompt.value,
        );
        warning.hidden = !extraQuestion && !inlineChoices;
        warning.textContent = [
          extraQuestion
            ? "Metinde birden fazla soru var. Ders hedefiyle ilgili olanı bırak."
            : "",
          inlineChoices
            ? "Seçenekler soru metninde de görünüyor olabilir. Şıkları aşağıdaki alanlardan kontrol et."
            : "",
        ]
          .filter(Boolean)
          .join(" ");
      };
      prompt.addEventListener("input", review);
      review();
    }
  }
  // Each pair is optional. Once one tag is set both must be different.
  for (const fieldset of form.querySelectorAll("fieldset")) {
    const [first, second] = fieldset.querySelectorAll(".wrongOption select");
    if (!first) continue;
    const validate = () => {
      first.required = !!second.value;
      second.required = !!first.value;
      second.setCustomValidity(
        first.value && first.value === second.value
          ? "İki yanlış seçenek için farklı etiketler seç."
          : "",
      );
    };
    fieldset.addEventListener("change", validate);
    validate();
  }
  const reading = form.elements.namedItem("reading");
  if (reading) reading.minLength = 4;
  if (lesson.plain) {
    for (const suffix of ["correct", "0", "1", "Tag0", "Tag1"]) {
      const original = form.elements.namedItem("initial" + suffix);
      const twin = form.elements.namedItem("plain" + suffix);
      if (!twin) continue;
      if (twin.tagName === "SELECT") twin.disabled = true;
      else twin.readOnly = true;
      const mirror = () => {
        twin.value = original.value;
      };
      original.addEventListener("input", mirror);
      original.addEventListener("change", mirror);
      mirror();
    }
  }
  const approval = form.elements.namedItem("approved");
  const checks = publicationChecks(
    form,
    questionKeys,
    lesson,
    envelope,
    previous,
    ai,
  );
  form.oninput = ({ target }) => {
    const changed = /^(initial|probe|transfer)([01])$/.exec(target.name);
    if (changed && tags.length) {
      const select = form.elements.namedItem(changed[1] + "Tag" + changed[2]);
      select.value = "";
      select.dispatchEvent(new Event("change", { bubbles: true }));
      $("approvalHint").textContent =
        "Şık değişti. Yanılgı etiketini yeniden seçin veya iki etiketi de kaldırın.";
    }
    if (target.name?.startsWith("tagName")) {
      const i = Number(target.name.slice(7));
      for (const select of form.querySelectorAll(".wrongOption select"))
        select.options[i + 1].textContent = tags[i][0] + " · " + target.value;
    }
    if (target === approval) {
      $("approvalHint").textContent = "";
    } else if (approval.checked) {
      approval.checked = false;
      $("approvalHint").textContent =
        "Taslak değişti. Yayımlamadan önce tekrar kontrol edip onayla.";
    }
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    if (!checks.allow()) return;
    const f = new FormData(e.target);
    const edited = {
      skill: f.get("skill"),
      strategy: f.get("strategy"),
      foundation: f.get("foundation"),
    };
    if (lesson.misconceptions != null)
      edited.misconceptions = editableTags
        ? Object.fromEntries(
            tags.map(([id], i) => [
              id,
              {
                ad: f.get("tagName" + i),
                note: f.get("tagNote" + i),
                ...(f.has("tagHint" + i) ? { hint: f.get("tagHint" + i) } : {}),
              },
            ]),
          )
        : lesson.misconceptions;
    if (editableTags)
      tags.forEach(([id], i) => {
        const tag = edited.misconceptions[id];
        if (!tag.hint?.trim()) delete tag.hint;
        const follow = f.get("follow_up" + i)?.trim();
        if (follow) tag.follow_up = follow;
      });
    if (f.has("reading")) edited.reading = f.get("reading");
    for (const k of questionKeys) {
      edited[k] = {
        prompt: f.get(k),
        correct: f.get(k + "correct"),
        wrong: [f.get(k + "0"), f.get(k + "1")],
        explanation: f.get(k + "exp"),
      };
      const selected = tags.length
        ? [f.get(k + "Tag0"), f.get(k + "Tag1")]
        : lesson[k].wrong_tags;
      if (selected?.length === 2 && selected.every(Boolean))
        edited[k].wrong_tags = selected;
    }
    if (edited.plain) {
      const { prompt, explanation } = edited.plain;
      edited.plain = { ...edited.initial, prompt, explanation };
    }
    for (const k of [...questionKeys, null]) {
      const from = k ? lesson[k] : lesson,
        to = k ? edited[k] : edited;
      for (const field of ["concept_id", "source_refs", "generation_method"])
        if (from[field] != null) to[field] = from[field];
    }
    for (const field of ["source_id", "selected_blocks", "review_reasons"]) {
      if (lesson[field] != null) edited[field] = lesson[field];
    }
    if (envelope.generationId)
      for (const k of questionKeys) {
        edited[k].source_refs = checks.references(k);
      }
    run(async () => {
      const payload = {
        ...(envelope.generationId
          ? { generation_id: envelope.generationId }
          : {}),
        ...(envelope.project_id && Number.isInteger(envelope.project_rev)
          ? {
              project_id: envelope.project_id,
              project_rev: envelope.project_rev,
            }
          : {}),
        lesson: edited,
        name: f.get("room"),
        approved: f.has("approved"),
      };
      const reviewed = [];
      for (;;) {
        try {
          const r = await api(
            "publish",
            reviewed.length ? { ...payload, reviewed } : payload,
            envelope.headers,
          );
          published(r, ai);
          break;
        } catch (error) {
          const match = error.message.match(
            / \[(initial|plain|probe|transfer)\]$/,
          );
          if (!match || reviewed.includes(match[1])) {
            checks.server(error);
            throw error;
          }
          const q = edited[match[1]];
          if (
            !confirm(
              [
                error.message.slice(0, match.index),
                q.prompt,
                "Doğru yanıt " + q.correct,
                "Diğer seçenekler " + q.wrong.join(" / "),
                q.explanation,
                "Bu soruyu ayrıca kontrol edip onaylıyor musun?",
              ].join("\n\n"),
            )
          )
            return;
          reviewed.push(match[1]);
        }
      }
    }, "Sınıf kodu oluşturuluyor…");
  };
}
const reportSteps = {
  initial: "İlk soru",
  plain: "Sadeleştirilmiş soru",
  probe: "Tanılayıcı soru",
  transfer: "Pekiştirme sorusu",
};
function reportExtras(d) {
  const listened = Number.isInteger(d.listened)
    ? `<p class="listenCount"><strong>${d.listened}</strong> tamamlanan oturumda en az bir sorunun sesli okuması başladı.</p>`
    : "";
  const byStep = d.wrong_choices_by_step;
  const groups = [];
  // A new report omits empty steps. The legacy list repeats initial.
  if (byStep && typeof byStep === "object" && !Array.isArray(byStep)) {
    for (const [key, title] of Object.entries(reportSteps))
      groups.push([title, Array.isArray(byStep[key]) ? byStep[key] : [], key]);
  } else if (Array.isArray(d.wrong_choices)) {
    groups.push(["İlk sorudaki etiketli yanlışlar", d.wrong_choices]);
  }
  if (!groups.length) return listened;
  return (
    listened +
    `<p class="helper">Etiketli yanlışlar devam eden oturumları da kapsar. Destek sayıları yalnız tamamlanan oturumlardan gelir. Etiketler öğretmene öneridir. Her katılım ayrı sayılır.</p>` +
    groups
      .map(
        ([title, choices, step]) => `<section class="wrongReport">
    <h3>${title}</h3>
    ${d.untagged_errors?.[step] ? `<p>Etiketsiz yanlış sayısı ${escapeText(d.untagged_errors[step])}</p>` : ""}
    ${
      choices.length
        ? `<ol>${[...choices]
            .sort((a, b) => b.count - a.count)
            .map(
              (item) =>
                `<li><span>${escapeText(item.id)}</span><div>${escapeText([d.selected_options?.[step]?.[item.id], item.ad || item.id].filter(Boolean).join(" · "))}</div><b>${escapeText(item.count)}</b></li>`,
            )
            .join("")}</ol>`
        : "<p>Bu aşamada etiketli yanlış yok.</p>"
    }
  </section>`,
      )
      .join("")
  );
}
async function report() {
  const { code, key } = room(),
    path = "rooms/" + encodeURIComponent(code),
    headers = { "X-Owner": key };
  const d = await api(path + "?include_insights=true", undefined, headers);
  view(
    "Öğretmen",
    `<div class="row reportHeading"><small>SINIF RAPORU</small><button id="refresh" class="alt">Sonuçları yenile</button></div>
    <h2>${escapeText(d.name)} · ${escapeText(d.skill)}</h2>
    ${codeCard(code)}
    <div class="grid counts">${[
      ["Başlayan oturum", d.started],
      ["Tamamlanan oturum", d.completed],
      ["Son soruda doğru", d.transfer + " / " + d.completed],
    ]
      .map(
        ([label, n]) =>
          `<div class="metric">${label}<strong>${n}</strong></div>`,
      )
      .join("")}</div>
    ${outcomeReport(d)}
    <h3>Tamamlanan oturumların yolları</h3>
    ${Object.entries(paths)
      .filter(
        ([key]) =>
          key !== "reading" ||
          d.routes.reading != null ||
          d.listened != null ||
          d.wrong_choices_by_step != null ||
          Array.isArray(d.wrong_choices),
      )
      .map(
        ([k, v]) =>
          `<div class="row route ${k}">${v}<b id="${k}">${d.routes[k] || 0}</b></div>`,
      )
      .join("")}
    ${reportExtras(d)}
    <p>${d.initial} oturumda ilk yanıt doğruydu. ${d.confident_errors} oturumda öğrenci emin olduğunu belirtti ancak yanlış yanıt verdi. Tekrar katılımlar ayrı sayılır.</p>
    ${reportWarning()}
    <button class="danger" id="close">Sınıfı sil</button>`,
  );
  bindCopy(code);
  $("refresh").onclick = () => run(report, "Rapor yenileniyor…");
  $("close").onclick = () => {
    if (confirm("Etkinlik ve oturum sonuçları silinsin mi?"))
      run(async () => {
        await api(path, undefined, headers, "DELETE");
        remember(null);
        home();
      });
  };
}
function codeCard(code) {
  return `<div class="notice row"><div>Etkinlik kodu<b class="code" id="code">${escapeText(code)}</b></div><button id="copy">Kodu kopyala</button></div>`;
}
function bindCopy(code) {
  $("copy").onclick = () =>
    run(async () => {
      try {
        await navigator.clipboard.writeText(code);
        $("copy").textContent = "Kopyalandı";
      } catch {
        throw Error(
          "Kopyalama izni yok. Etkinlik kodunu seçerek elle kopyalayabilirsin.",
        );
      }
    });
}
function reportWarning() {
  let saved = false;
  try {
    saved =
      JSON.parse(sessionStorage.getItem("payda:room"))?.key === room()?.key;
  } catch {
    /* The in-memory key still works until navigation. */
  }
  return `<p class="reportWarning">${
    saved
      ? "Rapor anahtarı bu sekmede saklanır. Yenilersen “Son sınıf raporunu aç” ile geri dönebilirsin. Sekmeyi kapatırsan veya yeni sınıf açarsan erişim kaybolur."
      : "Tarayıcı rapor anahtarını saklayamadı. Raporu kaybetmemek için bu sekmeyi yenileme veya kapatma."
  }</p>`;
}
function published(result, ai) {
  remember(result);
  view(
    "Öğretmen",
    `<small>03 / YAYIN · ${ai ? "YAPAY ZEKÂ TASLAĞI" : "HAZIR ÖRNEK"}</small><h2>Etkinlik sınıfa açıldı</h2>
    ${codeCard(result.code)}
    <p>Öğrenciler atölyede “Kodla katıl” seçeneğine bu kodu girer.</p>
    ${reportWarning()}
    <button id="openReport">Sınıf raporunu aç →</button>`,
  );
  bindCopy(result.code);
  $("openReport").onclick = () => run(report, "Rapor açılıyor…");
}
let currentSpeech = null;
function stopReading() {
  if (!currentSpeech) return;
  currentSpeech = null;
  window.speechSynthesis.cancel();
}
window.addEventListener("pagehide", stopReading);

function practice(d, solo = false) {
  const f = d.feedback;
  const feedback = f
    ? `<div class="notice"><h3>${f.correct ? "Doğru yanıt" : "Bir kez daha bakalım"}</h3>${escapeText(f.note ?? "")}${f.hint ? `<aside class="personalHint"><small>SANA BİR İPUCU</small>${escapeText(f.hint)}</aside>` : ""}${f.support ? `<div class="support ${escapeText(f.route)}"><small>YANITLARINA GÖRE ÖNERİ</small><b>${paths[f.route]}</b><br>${escapeText(f.support)}</div>` : ""}</div>`
    : "";
  if (d.step === "done") {
    view(
      "Sonuç",
      `<small>ÇALIŞMA TAMAMLANDI</small><h2>${escapeText(d.skill)}</h2>${feedback}
    ${Object.entries(d.scores)
      .map(
        ([k, v]) =>
          `<p class="row">${steps[k]} <b>${v ? "Doğru" : "Yanlış"}</b></p>`,
      )
      .join("")}
    <p>${escapeText(d.suggestion)} Bu kısa çalışma tek başına kalıcı öğrenmeyi göstermez.</p><button id="again">Başlangıca dön</button>`,
    );
    $("again").onclick = home;
    return;
  }
  let listened = false;
  const canListen =
    typeof window.speechSynthesis?.speak === "function" &&
    typeof window.speechSynthesis.cancel === "function" &&
    typeof window.SpeechSynthesisUtterance === "function";
  view(
    "Çalışma",
    `<small>${escapeText(d.skill)}</small>${feedback}
    <div class="questionHeading"><h3>${steps[d.step]}</h3>
    ${
      canListen
        ? `<button type="button" id="listen" class="alt">
       <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4zM15 9a4 4 0 0 1 0 6M18 5a9 9 0 0 1 0 14"/></svg>
       Dinle</button>`
        : ""
    }</div><h2>${escapeText(d.question.prompt)}</h2>
    <form id="answerForm">${d.question.options.map((o, i) => `<label class="pick"><input required type="radio" name="option" value="${i}">${escapeText(o)}</label>`).join("")}
    <label>Yanıtından ne kadar eminsin?<select required name="confidence"><option value="">Seç</option><option value="sure">Eminim</option><option value="unsure">Kararsızım</option><option value="guess">Tahmin ettim</option></select></label><button>Yanıtla →</button></form>`,
  );
  if (solo) {
    $("back").textContent = "← Çalışmayı bırak ve sil";
    $("back").onclick = () =>
      run(async () => {
        await api("solo", undefined, { "X-Attempt": d.id }, "DELETE");
        home();
      });
  }
  if (canListen) {
    $("listen").onclick = () => {
      const utterance = new SpeechSynthesisUtterance(
        [d.question.prompt, ...d.question.options].join(". "),
      );
      utterance.lang = "tr-TR";
      currentSpeech = utterance;
      utterance.onstart = () => {
        if (currentSpeech === utterance) listened = true;
      };
      utterance.onend = () => {
        if (currentSpeech === utterance) currentSpeech = null;
      };
      utterance.onerror = () => {
        if (currentSpeech !== utterance) return;
        currentSpeech = null;
        note.className = "error";
        note.textContent =
          "Sesli okuma başlatılamadı. Cihazın ses ve dil ayarlarını kontrol et.";
      };
      note.textContent = "";
      try {
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utterance);
      } catch {
        utterance.onerror();
      }
    };
  }
  $("answerForm").onsubmit = (e) => {
    e.preventDefault();
    stopReading();
    const data = new FormData(e.target);
    run(
      async () =>
        practice(
          await api(
            "answer",
            {
              step: d.step,
              choice: Number(data.get("option")),
              confidence: data.get("confidence"),
              listened: acceptsListened ? listened : undefined,
            },
            { "X-Attempt": d.id },
          ),
          solo,
        ),
      "Yanıt gönderiliyor…",
    );
  };
}
$("brand").onclick = home;
if (paired || !workshopJob.restore()) home();
