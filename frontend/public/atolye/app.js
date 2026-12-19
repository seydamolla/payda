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
  probe: "Ön bilgi kontrolü",
  transfer: "Yeni örnek",
};
const paths = {
  direct: "Doğrudan uygulama",
  foundation: "Temel bilgi desteği",
  strategy: "Yöntem desteği",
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
  lastRoom = value;
  try {
    if (value) sessionStorage.setItem("payda:room", JSON.stringify(value));
    else sessionStorage.removeItem("payda:room");
  } catch {
    /* Keep the current report accessible in memory. */
  }
}
let waiting = false;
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
  const timeout = setTimeout(() => controller.abort(), 125000);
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
      data = await response.json();
    } catch {
      throw Error(fallback);
    }
    if (!response.ok) {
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
      throw Error(typeof data?.detail === "string" ? data.detail : fallback);
    }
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
  note.textContent = "";
  page.innerHTML = `<nav><button class="link" id="back">← Başlangıç</button><b>${title}</b></nav><section class="sheet">${html}</section>`;
  $("back").onclick = home;
  scrollTo(0, 0);
}
function home() {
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
    <p>Yapay zekâ üç soru hazırlar. Kişisel bilgi içermeyen ders notları kullan.</p>
    <form>
    <label>Öğrenme hedefi<input required minlength="3" maxlength="200" id="goal" placeholder="Ör. Ardışık yüzde değişimlerini hesaplama"></label>
    <label class="upload">Dosyadan aktar<input type="file" accept=".pdf,.jpg,.jpeg,.png,.txt,.webp" id="file"><span>PDF, görsel veya TXT · En fazla 10 MB ve 5 sayfa</span></label>
    <label>Ders notu<textarea required minlength="3" rows="5" id="source" aria-describedby="count" placeholder="Ders metnini buraya yapıştır veya dosyadan aktar."></textarea></label>
    <div class="row helper"><span id="fileInfo"></span><span id="count"></span></div>
    <div class="row"><button>Yapay zekâ ile hazırla</button><button type="button" id="example" class="alt">Hazır yüzde örneğini kullan</button></div></form>`,
  );
  const area = $("source"),
    file = $("file"),
    goal = $("goal");
  const update = () => {
    const length = Array.from(area.value.trim()).length;
    $("count").textContent = length + " / 4500 karakter";
    const error =
      length > 4500
        ? "Metin uzun. İlgili bölümü seçerek 4500 karaktere kısalt."
        : length < 3
          ? "En az üç karakterlik bir ders notu gir."
          : "";
    area.setCustomValidity(error);
    $("count").classList.toggle("invalid", length > 4500);
  };
  area.value = previous.source || "";
  goal.value = previous.goal || "";
  update();
  area.oninput = () => {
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
  const fields = () => ({ source: area.value.trim(), goal: goal.value.trim() });
  const go = async (body) =>
    teacher
      ? preview(await api(body ? "draft" : "example", body), !!body, fields())
      : practice(await api("solo", body ?? null));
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
      "Model soruları hazırlıyor. Bu işlem yaklaşık bir dakika sürebilir.",
    );
  };
}
function preview(lesson, ai, previous) {
  const input = (name, label, value, max = 520) =>
    `<label>${label}<textarea required maxlength="${max}" name="${name}">${escapeText(value)}</textarea></label>`;
  view(
    "Öğretmen",
    `<small>02 / ${ai ? "YAPAY ZEKÂ TASLAĞI" : "HAZIR ÖRNEK"}</small><h2>İncele ve paylaş</h2>
  <p>Sınıf kodu bu etkinliğe özeldir. Yanıtları ve ipuçlarını yayımlamadan önce doğrula.</p>
  <button class="link" id="editSource">← Kaynağa dön</button>
  <form><label>Sınıf adı<input name="room" placeholder="Ör. 8-A" required maxlength="64"></label>
  ${input("skill", "Beceri", lesson.skill, 180)}
  ${Object.entries(steps)
    .map(
      ([key, label]) => `<fieldset><legend>${label}</legend>
  ${input(key, "Soru", lesson[key].prompt)}${input(key + "correct", "Doğru cevap", lesson[key].correct, 180)}
  ${lesson[key].wrong.map((w, i) => input(key + i, "Diğer seçenek " + (i + 1), w, 180)).join("")}
  ${input(key + "exp", "Açıklama", lesson[key].explanation)}</fieldset>`,
    )
    .join("")}
  ${input("foundation", "Temel bilgi desteği", lesson.foundation)}${input("strategy", "Yöntem desteği", lesson.strategy)}
  <label><input type="checkbox" name="approved" required> Soruları, yanıtları ve açıklamaları kontrol ettim.</label>
  <p class="helper" id="approvalHint" role="status"></p>
  <button>Onayla ve sınıf kodu oluştur</button></form>`,
  );
  $("editSource").onclick = () => {
    if (confirm("Taslak düzenlemeleri bırakılıp ders notuna dönülsün mü?"))
      source(true, previous);
  };
  const form = page.querySelector("form");
  const approval = form.elements.namedItem("approved");
  form.oninput = ({ target }) => {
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
    const f = new FormData(e.target);
    const edited = {
      skill: f.get("skill"),
      strategy: f.get("strategy"),
      foundation: f.get("foundation"),
    };
    for (const k of Object.keys(steps))
      edited[k] = {
        prompt: f.get(k),
        correct: f.get(k + "correct"),
        wrong: [f.get(k + "0"), f.get(k + "1")],
        explanation: f.get(k + "exp"),
      };
    run(async () => {
      const r = await api("publish", {
        lesson: edited,
        name: f.get("room"),
        approved: f.has("approved"),
      });
      published(r);
    }, "Sınıf kodu oluşturuluyor…");
  };
}
async function report() {
  const { code, key } = room(),
    path = "rooms/" + encodeURIComponent(code),
    headers = { "X-Owner": key };
  const d = await api(path, undefined, headers);
  view(
    "Öğretmen",
    `<div class="row"><small>SINIF RAPORU</small><button id="refresh" class="alt">Sonuçları yenile</button></div>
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
    <h3>Tamamlanan oturumların yolları</h3>
    ${Object.entries(paths)
      .map(
        ([k, v]) =>
          `<div class="row route ${k}">${v}<b id="${k}">${d.routes[k] || 0}</b></div>`,
      )
      .join("")}
    <p>İlk soruda doğru yanıt veren ${d.initial}, emin olup yanlış yanıt veren ${d.confident_errors} oturum var. Tekrar katılımlar ayrı sayılır.</p>
    <p class="helper">Bu sekmeyi açık tut. Yeni sınıf açtığında veya sekmeyi kapattığında son rapora erişim kaybolabilir.</p>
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
function published(result) {
  remember(result);
  view(
    "Öğretmen",
    `<small>03 / YAYIN</small><h2>Etkinlik sınıfa açıldı</h2>
    ${codeCard(result.code)}
    <p>Öğrenciler atölyede “Kodla katıl” seçeneğine bu kodu girer. Rapor için öğretmen sekmesini açık tut.</p>
    <button id="openReport">Sınıf raporunu aç →</button>`,
  );
  bindCopy(result.code);
  $("openReport").onclick = () => run(report, "Rapor açılıyor…");
}
function practice(d) {
  const f = d.feedback;
  const feedback = f
    ? `<div class="notice"><h3>${f.correct ? "Doğru yanıt" : "Bir kez daha bakalım"}</h3>${escapeText(f.note)}${f.support ? `<div class="support ${f.route}"><small>YANITLARINA GÖRE ÖNERİ</small><b>${paths[f.route]}</b><br>${escapeText(f.support)}</div>` : ""}</div>`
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
  view(
    "Çalışma",
    `<small>${escapeText(d.skill)}</small>${feedback}<h3>${steps[d.step]}</h3><h2>${escapeText(d.question.prompt)}</h2>
    <form id="answerForm">${d.question.options.map((o, i) => `<label class="pick"><input required type="radio" name="option" value="${i}">${escapeText(o)}</label>`).join("")}
    <label>Yanıtından ne kadar eminsin?<select required name="confidence"><option value="">Seç</option><option value="sure">Eminim</option><option value="unsure">Kararsızım</option><option value="guess">Tahmin ettim</option></select></label><button>Yanıtla →</button></form>`,
  );
  page.querySelector("form").onsubmit = (e) => {
    e.preventDefault();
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
            },
            { "X-Attempt": d.id },
          ),
        ),
      "Yanıt gönderiliyor…",
    );
  };
}
$("brand").onclick = home;
home();
