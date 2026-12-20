"use strict";
const $ = (id) => document.getElementById(id),
  page = $("page"),
  note = $("status");
const escapeText = (x) =>
  String(x ?? "")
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
const FALLBACK_TOPICS = [
  {
    subject: "Matematik",
    topics: [
      "Ardışık yüzde değişimleri",
      "Oran ve orantı problemleri",
      "Kesirlerde işlemler",
      "Birinci dereceden bir bilinmeyenli denklemler",
      "Üslü ifadeler",
      "Olasılık ve veri analizi",
    ],
  },
  {
    subject: "Türkçe",
    topics: [
      "Paragrafta ana düşünce",
      "Cümlede anlam ilişkileri (neden-sonuç, amaç-sonuç)",
      "Söz sanatları",
      "Fiilimsiler",
      "Yazım kuralları ve noktalama işaretleri",
    ],
  },
  {
    subject: "Fen Bilimleri",
    topics: [
      "Kuvvet, hareket ve sürtünme",
      "Maddenin halleri ve ısı alışverişi",
      "Hücre ve bölünmeler",
      "Elektrik devreleri",
      "Su döngüsü ve ekosistemler",
    ],
  },
  {
    subject: "Sosyal Bilgiler",
    topics: [
      "Harita okuma ve ölçek",
      "İklim tipleri ve yaşam",
      "Haklar, sorumluluklar ve demokrasi",
      "Üretim, dağıtım ve tüketim",
    ],
  },
  {
    subject: "İngilizce",
    topics: [
      "Simple Present vs Present Continuous",
      "Simple Past Tense",
      "Comparatives and Superlatives",
      "Reading Comprehension & Inference",
    ],
  },
];
let cachedTopics = null;
const catalogGoals = new Map();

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
try {
  document.documentElement.toggleAttribute("data-quiet", localStorage.getItem("payda:pause") === "1");
} catch {}
const motionControl = document.querySelector(".motionControl");
if (motionControl) {
  const syncMotion = () => {
    const paused = document.documentElement.hasAttribute("data-quiet");
    motionControl.setAttribute("aria-label", paused ? "Hareketi başlat" : "Hareketi durdur");
    motionControl.title = motionControl.getAttribute("aria-label");
    motionControl.hidden = false;
  };
  motionControl.onclick = () => {
    const paused = document.documentElement.toggleAttribute("data-quiet");
    try { localStorage.setItem("payda:pause", paused ? "1" : "0"); } catch {}
    syncMotion();
  };
  syncMotion();
}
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

let currentSpeech = null;
function stopReading() {
  if (!currentSpeech) return;
  currentSpeech = null;
  try {
    window.speechSynthesis?.cancel();
  } catch {}
}

let cameraStream = null;
function stopCamera() {
  if (!cameraStream) return;
  for (const track of cameraStream.getTracks()) {
    try {
      track.stop();
    } catch {}
  }
  cameraStream = null;
}

let reportPollTimer = null;
function stopLiveReport() {
  if (reportPollTimer != null) {
    clearInterval(reportPollTimer);
    reportPollTimer = null;
  }
}

window.addEventListener("pagehide", () => {
  stopReading();
  stopCamera();
  stopLiveReport();
});

let waiting = false;
let acceptsListened = true;
async function run(action, message = "İşleniyor…") {
  if (waiting) return;
  waiting = true;
  const controls = [
    ...document.querySelectorAll(
      "button:enabled:not(.motionControl), input:enabled, textarea:enabled, select:enabled",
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
  const generating =
    options.method === "POST" &&
    (url.endsWith("/draft") ||
      url.endsWith("/solo") ||
      url.endsWith("/generations") ||
      (url.endsWith("/ai-assist") && new Headers(options.headers).has("X-Owner")));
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
      if (
        response.status === 422 &&
        url.endsWith("/learn/answer") &&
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
      if (url.endsWith("/learn/answer") && [404, 409].includes(response.status))
        throw Error(
          "Bu oturum kapandı veya yanıt daha önce alındı. Öğretmenine danışıp başlangıçtan güncel kodla tekrar katıl.",
        );
      if (
        url.endsWith("/publish") &&
        response.status === 422 &&
        data?.detail ===
          "Yüzde hesabını ve seçenekleri kontrol edip yeniden deneyin."
      ) {
        const err = Error(
          data.detail +
            " Doğrudan yüzde sorularında doğru yanıtı ve iki yanlış seçeneği 40 TL gibi tutarlar halinde yaz. Sade soruyu da kontrol et.",
        );
        err.status = response.status;
        throw err;
      }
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
      : path === "draft" ||
          path === "generations" ||
          (path === "solo" && method === "POST")
        ? "Sorular hazırlanamadı. Notların korunuyor. Bağlantıyı kontrol edip tekrar dene."
        : "Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar dene.";
  return request(
    "/api/v1/learn/" + path,
    {
      method,
      headers: { "Content-Type": "application/json", ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    fallback,
  );
}

function view(title, html) {
  delete page.dataset.scene;
  stopReading();
  stopCamera();
  stopLiveReport();
  note.textContent = "";
  page.innerHTML = `<nav><button class="link" id="back">← Başlangıç</button><b>${title}</b></nav><section class="sheet">${html}</section>`;
  $("back").onclick = home;
  scrollTo(0, 0);
}

function home() {
  delete page.dataset.scene;
  const entry = new URLSearchParams(location.search).get("mod");
  if (["katil", "gorev", "konu", "dosya", "kamera", "metin"].includes(entry)) {
    location.assign("/");
    return;
  }
  if (!paired) workshopJob.clear();
  stopReading();
  stopCamera();
  stopLiveReport();
  note.textContent = "";
  page.innerHTML = `<section class="hero"><div><small>ÇALIŞMA ATÖLYESİ</small><h1>Nasıl <em>ilerleyelim?</em></h1><p>Bir etkinlik hazırla, sınıfına katıl veya kendi notlarınla çalış.</p></div>
    <campus-picture scene="workshop" aria-hidden="true"></campus-picture>
  </section><div class="grid">${[
    [
      "Öğretmen",
      paired ? "Kaynaklarını ve materyallerini bu telefonda düzenle." : "Kaynağından etkinlik hazırla, incele ve sınıfa gönder.",
      paired ? "Öğretmen alanını aç" : "Etkinlik hazırla",
    ],
    [
      "Öğrenci",
      "Öğretmeninin paylaştığı kodla sınıf etkinliğine katıl.",
      "Kodla katıl",
    ],
    [
      "Bireysel çalışma",
      "Sınıf kodu olmadan kendi ders notlarınla çalış.",
      "Çalışmaya başla",
    ],
  ]
    .map(
      ([a, b, c], i) =>
        `<button class="card" id="mode${i}"><i>0${i + 1}</i><h2>${a}</h2><p>${b}</p><b>${c} →</b></button>`,
    )
    .join("")}</div>
    ${room() ? '<button id="resume" class="alt">Son sınıf raporunu aç</button>' : ""}`;
  $("mode0").onclick = () => paired ? location.assign("/?alan=ogretmen") : source(true);
  $("mode1").onclick = join;
  $("mode2").onclick = () => source(false);
  if (room()) $("resume").onclick = () => run(report);
  scrollTo(0, 0);
}

function join(showAssignments = false) {
  view(
    "Öğrenci",
    `<div class="joinScene" aria-hidden="true">
      <campus-picture scene="join" aria-hidden="true"></campus-picture>
    </div>
    <div class="joinBody">
      <h2>Sınıfına <em>katıl</em></h2>
      <p id="codeHint">Öğretmeninin verdiği 8 karakterli kodu yaz veya yapıştır.</p>
      <form>
        <label for="code">Etkinlik kodu</label>
        <div class="joinEntry">
          <div class="codeCells" aria-hidden="true">${"<i></i>".repeat(8)}</div>
          <input required id="code" aria-describedby="codeHint" maxlength="8" autocomplete="off" autocapitalize="characters" spellcheck="false" enterkeyhint="go">
        </div>
        <button>Başla →</button>
      </form>
    </div>`,
  );
  const field = $("code");
  const cells = page.querySelectorAll(".codeCells i");
  const highlight = () => {
    const cursor = field.selectionStart ?? 0;
    cells.forEach((cell, i) => {
      cell.classList.toggle("written", i < field.value.length);
      cell.classList.toggle("next", i === cursor);
    });
  };
  field.addEventListener("focus", highlight);
  field.addEventListener("selectionchange", highlight);
  field.addEventListener("keyup", highlight);
  field.addEventListener("click", highlight);
  field.addEventListener("paste", (event) => {
    const pasted = event.clipboardData?.getData("text");
    if (!pasted) return;
    event.preventDefault();
    const code = pasted.replace(/[\s-]/g, "");
    const from = field.selectionStart ?? 0;
    const to = field.selectionEnd ?? from;
    if (field.value.length - (to - from) + code.length > 8) {
      field.setAttribute("aria-invalid", "true");
      note.className = "error";
      note.textContent = "Etkinlik kodu 8 karakter olmalı.";
      return;
    }
    field.setRangeText(code, from, to, "end");
    field.dispatchEvent(new Event("input"));
  });
  let previous;
  try {
    previous = sessionStorage.getItem("payda:completed");
  } catch {}
  if (previous) {
    const resume = document.createElement("button");
    resume.className = "alt";
    resume.textContent = "Son görevlerimi aç";
    resume.onclick = () => {
      view("Öğrenci", assignmentPanel() + '<button id="forgetAttempt">Bu oturumu unut</button>');
      bindAssignments(previous);
      $("checkAssignments").click();
      $("forgetAttempt").onclick = () => {
        try { sessionStorage.removeItem("payda:completed"); } catch {}
        join();
      };
    };
    page.querySelector("form").after(resume);
    if (showAssignments === true) return resume.click();
  }
  field.oninput = () => {
    highlight();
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

function normalizeTopics(raw) {
  if (!raw) return FALLBACK_TOPICS;
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray(raw.subjects)
      ? raw.subjects
      : Array.isArray(raw.topics)
        ? raw.topics
        : null;
  if (list && list.length) {
    if (list.every((item) => item && Array.isArray(item.topics))) {
      const normalized = list
        .map((item) => ({
          subject: String(item.subject || item.name || item.title || "").trim(),
          topics: item.topics
            .map((t) =>
              typeof t === "string"
                ? t.trim()
                : String(t?.topic || t?.title || t?.name || "").trim(),
            )
            .filter(Boolean),
        }))
        .filter((item) => item.subject && item.topics.length);
      if (normalized.length) return normalized;
    }
    const grouped = new Map();
    for (const item of list) {
      const subj = String(item?.subject || item?.ders || "").trim();
      const top = String(item?.topic || item?.title || item?.name || "").trim();
      if (!subj || !top) continue;
      if (!grouped.has(subj)) grouped.set(subj, []);
      if (!grouped.get(subj).includes(top)) grouped.get(subj).push(top);
    }
    if (grouped.size)
      return [...grouped.entries()].map(([subject, topics]) => ({
        subject,
        topics,
      }));
  }
  if (typeof raw === "object" && !Array.isArray(raw)) {
    const entries = Object.entries(raw)
      .filter(([, val]) => Array.isArray(val))
      .map(([subject, topics]) => ({
        subject: subject.trim(),
        topics: topics.map((t) => String(t).trim()).filter(Boolean),
      }))
      .filter((item) => item.subject && item.topics.length);
    if (entries.length) return entries;
  }
  return FALLBACK_TOPICS;
}

async function loadTopics() {
  if (cachedTopics) return cachedTopics;
  try {
    let data;
    try {
      data = await api("topics", undefined);
    } catch (error) {
      if (!paired || error.status !== 404) throw error;
      data = await (await fetch("/atolye/topics.json", {mode:"same-origin"})).json();
    }
    cachedTopics = normalizeTopics(data);
    if (Array.isArray(data?.subjects)) {
      for (const entry of data.subjects) {
        if (!Array.isArray(entry?.topics)) continue;
        for (const item of entry.topics) {
          if (typeof item?.goal === "string")
            catalogGoals.set(JSON.stringify([entry.subject, item.topic]), item.goal);
        }
      }
    }
  } catch {
    cachedTopics = FALLBACK_TOPICS;
  }
  return cachedTopics;
}

function source(teacher, previous = {}) {
  const initialMode = previous.focusNotes ? "text" :
    previous.source_mode === "camera"
      ? "camera"
      : previous.source_mode === "topic"
        ? "topic"
        : "pdf";
  view(
    teacher ? "Öğretmen" : "Bireysel çalışma",
    `<small>01 / KAYNAK</small><h2>Bugün ne <em>çalışıyoruz?</em></h2>
    <p>Bir kaynak veya konu seç. Notlarında kişisel bilgi kullanma.</p>
    <div class="creationModes" role="group" aria-label="Soru oluşturma seçenekleri">
      <button type="button" id="modePdf" aria-pressed="${initialMode === "pdf"}">Dosya yükle</button>
      <button type="button" id="modeCamera" aria-pressed="${initialMode === "camera"}">Fotoğraf çek</button>
      <button type="button" id="modeTopic" aria-pressed="${initialMode === "topic"}">Konu seç</button>
      <button type="button" id="modeText" aria-pressed="${initialMode === "text"}">Metin gir</button>
    </div>
    <form>
      <div id="panelPdf" class="modePanel">
        <label class="upload">Dosyadan aktar<input type="file" accept=".pdf,.txt,.jpg,.jpeg,.png,.webp" id="file"><span>PDF, görsel veya TXT · En fazla 10 MB ve 5 sayfa</span></label>
      </div>
      <div id="panelCamera" class="modePanel" hidden>
        <div class="cameraBox">
          <div class="cameraControls">
            <button type="button" id="openCamera" class="alt">Kamerayı aç</button>
            <button type="button" id="capturePhoto" hidden>Fotoğraf çek</button>
            <button type="button" id="closeCamera" class="alt" hidden>Kamerayı kapat</button>
          </div>
          <video id="cameraPreview" playsinline muted hidden></video>
          <canvas id="cameraCanvas" hidden></canvas>
          <p id="cameraStatus" class="helper" role="status"></p>
        </div>
        <label class="upload">Fotoğraf seç veya kamera ile çek<input type="file" accept="image/*" capture="environment" id="cameraFile"><span>JPG, PNG veya WEBP · OCR ile metin çıkarılır</span></label>
      </div>
      <div id="panelTopic" class="modePanel" hidden>
        <div class="topicGrid">
          <label>Ders<select id="subjectSelect"></select></label>
          <label>Konu<select id="topicSelect"></select></label>
          <label>Özel konu<input id="topicCustom" maxlength="160" placeholder="Listede yoksa kendi konunu yaz"></label>
          <label>Sınıf (isteğe bağlı)<select id="gradeSelect">
            <option value="">Seçilmedi</option>
            ${[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
              .map((g) => `<option value="${g}">${g}. Sınıf</option>`)
              .join("")}
          </select></label>
        </div>
        <p id="topicInfo" class="helper">Konu seçtiğinde ders notu eklemeden doğrudan soru üretebilirsin.</p>
      </div>
      <label>Öğrenme hedefi<input required minlength="3" maxlength="200" id="goal" placeholder="Ör. Su döngüsünü açıklamak"></label>
      <label id="sourceLabel">Ders notu<textarea required minlength="3" rows="5" id="source" aria-describedby="count" placeholder="Ders metnini buraya yapıştır veya dosyadan aktar."></textarea></label>
      <div class="row helper"><span id="fileInfo"></span><span id="count"></span></div>
      <p id="lengthIssue" class="reportWarning" hidden role="alert"></p>
      <button id="createLesson">Yapay zekâ ile hazırla</button>
    </form>`,
  );

  const area = $("source"),
    file = $("file"),
    cameraFile = $("cameraFile"),
    goal = $("goal"),
    modePdf = $("modePdf"),
    modeCamera = $("modeCamera"),
    modeTopic = $("modeTopic"),
    modeText = $("modeText"),
    panelPdf = $("panelPdf"),
    panelCamera = $("panelCamera"),
    panelTopic = $("panelTopic"),
    openCameraBtn = $("openCamera"),
    capturePhotoBtn = $("capturePhoto"),
    closeCameraBtn = $("closeCamera"),
    cameraPreview = $("cameraPreview"),
    cameraCanvas = $("cameraCanvas"),
    cameraStatus = $("cameraStatus"),
    subjectSelect = $("subjectSelect"),
    topicSelect = $("topicSelect"),
    topicCustom = $("topicCustom"),
    gradeSelect = $("gradeSelect");

  const clearDraft = () => { if (teacher) workshopJob.clear(); };
  let activeMode = initialMode;
  let sourceOrigin =
    previous.source_mode === "pdf" || previous.source_mode === "camera"
      ? previous.source_mode
      : null;
  let pages = previous.pages || [];
  let topicsData = null;
  let autoGoalValue = "";

  const update = () => {
    const length = Array.from(area.value.trim()).length;
    $("count").textContent = length + " / 60000 karakter";
    const isTopic = activeMode === "topic";
    area.required = !isTopic;
    area.rows = isTopic ? 2 : 5;
    const error =
      length > 60000
        ? "Metin uzun. İlgili bölümü seçerek 60000 karaktere kısalt."
        : (!isTopic || length > 0) && length < 3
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

  function populateTopicsForSubject(selectedTopic) {
    if (!topicsData) return;
    const entry =
      topicsData.find((item) => item.subject === subjectSelect.value) ||
      topicsData[0];
    const items = entry?.topics || [];
    topicSelect.innerHTML = items
      .map(
        (t) =>
          `<option value="${escapeText(t)}"${t === selectedTopic ? " selected" : ""}>${escapeText(t)}</option>`,
      )
      .join("");
  }

  function syncGoalFromTopic() {
    if (activeMode !== "topic") return;
    const chosen = topicCustom.value.trim() || topicSelect.value.trim();
    if (!chosen) return;
    const current = goal.value.trim();
    if (!current || current === autoGoalValue) {
      goal.value = topicCustom.value.trim() ||
        catalogGoals.get(JSON.stringify([subjectSelect.value, chosen])) || chosen;
      autoGoalValue = goal.value;
    }
  }

  async function ensureTopicsLoaded() {
    if (topicsData) return;
    $("topicInfo").textContent = "Konular yükleniyor…";
    topicsData = await loadTopics();
    if (!subjectSelect.isConnected) return;
    subjectSelect.innerHTML = topicsData
      .map(
        (item) =>
          `<option value="${escapeText(item.subject)}"${item.subject === previous.subject ? " selected" : ""}>${escapeText(item.subject)}</option>`,
      )
      .join("");
    populateTopicsForSubject(previous.topic);
    if (previous.topic && !Array.from(topicSelect.options).some(o => o.value === previous.topic)) {
      topicCustom.value = previous.topic;
    }
    if (previous.grade_level) {
      gradeSelect.value = String(previous.grade_level);
    }
    $("topicInfo").textContent =
      "Konu seçtiğinde ders notu eklemeden doğrudan soru üretebilirsin.";
    if (previous.custom && activeMode === "topic") {
      topicSelect.selectedIndex = -1;
      topicCustom.focus({preventScroll:true});
    } else {
      syncGoalFromTopic();
    }
  }

  function resetCameraUi() {
    stopCamera();
    cameraPreview.srcObject = null;
    cameraPreview.hidden = true;
    capturePhotoBtn.hidden = true;
    closeCameraBtn.hidden = true;
    openCameraBtn.hidden = false;
  }

  function setMode(nextMode) {
    activeMode = nextMode;
    page.dataset.scene = nextMode;
    const scenes = {topic: "compare", text: "notebook", camera: "workshop", pdf: "library"};
    const nav = page.querySelector("nav");
    const picture = nav.querySelector("campus-picture") || document.createElement("campus-picture");
    picture.setAttribute("aria-hidden", "true");
    picture.setAttribute("scene", scenes[nextMode] || "teacher");
    if (!picture.isConnected) nav.append(picture);
    if (nextMode !== "camera") resetCameraUi();
    if (nextMode !== "topic" && goal.value === autoGoalValue) goal.value = "";
    modeText.setAttribute("aria-pressed", String(nextMode === "text"));
    modePdf.classList.toggle("active", nextMode === "pdf");
    modeCamera.classList.toggle("active", nextMode === "camera");
    modeTopic.classList.toggle("active", nextMode === "topic");
    modePdf.setAttribute("aria-pressed", String(nextMode === "pdf"));
    modeCamera.setAttribute("aria-pressed", String(nextMode === "camera"));
    modeTopic.setAttribute("aria-pressed", String(nextMode === "topic"));
    panelPdf.hidden = nextMode !== "pdf";
    panelCamera.hidden = nextMode !== "camera";
    panelTopic.hidden = nextMode !== "topic";
    $("sourceLabel").firstChild.textContent =
      nextMode === "topic" ? "Kendi kaynak metnin (isteğe bağlı)" : "Ders notu";
    area.placeholder =
      nextMode === "topic"
        ? "İstersen konuyla ilgili kısa bir not ekleyebilirsin."
        : "Ders metnini buraya yapıştır veya dosyadan aktar.";
    note.textContent = "";
    update();
    if (nextMode === "topic") {
      if (topicsData) syncGoalFromTopic();
      else void ensureTopicsLoaded();
    }
  }

  modeText.onclick = () => { setMode("text"); area.focus(); };
  modePdf.onclick = () => setMode("pdf");
  modeCamera.onclick = () => setMode("camera");
  modeTopic.onclick = () => setMode("topic");

  subjectSelect.onchange = () => {
    clearDraft();
    topicCustom.value = "";
    populateTopicsForSubject();
    syncGoalFromTopic();
  };
  topicSelect.onchange = () => {
    clearDraft();
    topicCustom.value = "";
    syncGoalFromTopic();
  };
  topicCustom.oninput = () => {
    clearDraft();
    syncGoalFromTopic();
  };
  gradeSelect.onchange = () => clearDraft();

  function inferGoalFromExtract(data, filename) {
    const candidate =
      (typeof data?.title === "string" && data.title.trim()) ||
      (data?.pages?.[0]?.text || "")
        .split(/\r?\n/)
        .map((line) => line.trim())
        .find((line) => line.length >= 3) ||
      String(filename || "")
        .replace(/\.[^.]+$/, "")
        .replace(/[-_]+/g, " ")
        .trim();
    return candidate ? candidate.slice(0, 140) : "";
  }

  function extractDocument(documentFile, origin, inputEl) {
    if (!documentFile) return;
    $("fileInfo").textContent = "";
    if (origin === "camera") cameraStatus.textContent = "";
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
        if (inputEl) inputEl.value = "";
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
        if (inputEl) inputEl.value = "";
        return;
      }
      clearDraft();
      sourceOrigin = origin;
      pages = data.pages.map(({ number, text: pageText }, i) => ({
        number: number ?? i + 1,
        text: pageText,
      }));
      area.value = text;
      if (!goal.value.trim()) {
        const inferred = inferGoalFromExtract(data, documentFile.name);
        if (inferred.length >= 3) goal.value = inferred;
      }
      update();
      const warnings = [
        ...new Set(
          (data.warnings || [])
            .map((w) => (typeof w === "string" ? w : w?.kind || w?.message))
            .filter(Boolean),
        ),
      ];
      let info =
        data.pages.length + " sayfa aktarıldı · Metni düzenleyebilirsin.";
      if (warnings.length)
        info += " Kişisel bilgileri kontrol et (" + warnings.join(", ") + ").";
      $("fileInfo").textContent = info;
      if (origin === "camera") cameraStatus.textContent = info;
      if (!area.validity.valid) throw Error(area.validationMessage);
    }, origin === "camera" ? "Fotoğraftan OCR ile metin çıkarılıyor…" : "Belgeden ders metni çıkarılıyor…");
  }

  file.onclick = () => {
    file.value = "";
  };
  file.onchange = () => extractDocument(file.files[0], "pdf", file);

  cameraFile.onclick = () => {
    cameraFile.value = "";
  };
  cameraFile.onchange = () =>
    extractDocument(cameraFile.files[0], "camera", cameraFile);

  openCameraBtn.onclick = async () => {
    note.textContent = "";
    cameraStatus.textContent = "";
    if (!navigator.mediaDevices?.getUserMedia) {
      cameraStatus.textContent =
        "Bu tarayıcıda canlı kamera desteklenmiyor. Aşağıdan fotoğraf seçebilirsin.";
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false,
      });
      cameraStream = stream;
      cameraPreview.srcObject = stream;
      cameraPreview.hidden = false;
      await cameraPreview.play().catch(() => {});
      openCameraBtn.hidden = true;
      capturePhotoBtn.hidden = false;
      closeCameraBtn.hidden = false;
      cameraStatus.textContent =
        "Kamera hazır. Sayfayı çerçevele ve Fotoğraf çek düğmesine bas.";
    } catch (err) {
      resetCameraUi();
      const name = err?.name || "";
      if (name === "NotAllowedError" || name === "PermissionDeniedError") {
        cameraStatus.textContent =
          "Kamera izni verilmedi. Tarayıcı ayarlarından izin verebilir veya aşağıdan fotoğraf seçebilirsin.";
      } else if (name === "NotFoundError" || name === "DevicesNotFoundError") {
        cameraStatus.textContent =
          "Kullanılabilir kamera bulunamadı. Aşağıdan fotoğraf seçebilirsin.";
      } else {
        cameraStatus.textContent =
          "Kamera açılamadı. Aşağıdan fotoğraf seçerek OCR ile devam edebilirsin.";
      }
    }
  };

  closeCameraBtn.onclick = () => {
    resetCameraUi();
    cameraStatus.textContent = "Kamera kapatıldı.";
  };

  capturePhotoBtn.onclick = async () => {
    const width = cameraPreview.videoWidth || 1280;
    const height = cameraPreview.videoHeight || 720;
    cameraCanvas.width = width;
    cameraCanvas.height = height;
    const ctx = cameraCanvas.getContext("2d");
    if (!ctx) {
      cameraStatus.textContent =
        "Görüntü yakalanamadı. Aşağıdan fotoğraf seçebilirsin.";
      return;
    }
    ctx.drawImage(cameraPreview, 0, 0, width, height);
    const blob = await new Promise((resolve) =>
      cameraCanvas.toBlob(resolve, "image/jpeg", 0.9),
    );
    resetCameraUi();
    if (!blob) {
      cameraStatus.textContent =
        "Fotoğraf oluşturulamadı. Aşağıdan fotoğraf seçebilirsin.";
      return;
    }
    const photoFile = new File([blob], "kamera-sayfa.jpg", {
      type: "image/jpeg",
    });
    extractDocument(photoFile, "camera");
  };

  area.value = previous.source || "";
  goal.value = previous.goal || "";
  goal.oninput = () => {
    clearDraft();
    if (goal.value.trim() !== autoGoalValue) autoGoalValue = "";
  };
  area.oninput = () => {
    clearDraft();
    pages = [];
    if (activeMode === "pdf") sourceOrigin = null;
    $("fileInfo").textContent = "";
    note.textContent = "";
    update();
  };

  let studyEnabled = !paired;
  if (paired) {
    const submit = $("createLesson");
    submit.disabled = true;
    const notice = document.createElement("p");
    notice.className = "notice";
    notice.textContent = "Telefon bağlantısı kontrol ediliyor…";
    submit.before(notice);
    Promise.resolve().then(() => fetch("/api/phone/features", {
      headers: { "X-Payda-Session": sessionStorage.getItem("payda-phone") || "" },
      mode: "same-origin", cache: "no-store", redirect: "error",
      signal: AbortSignal.timeout(6000)
    })).then(async response => {
      if (response.status === 404) {
        submit.hidden = true;
        notice.textContent = "Bu bağlantıda dersleri inceleyebilir ve sınıfa katılabilirsin. Bireysel soru üretimi için güncel telefon bağlantısı gerekli.";
        return;
      }
      if (!response.ok) throw Error();
      const { study } = await response.json();
      if (study === true) {
        studyEnabled = true;
        submit.disabled = false;
        notice.remove();
      } else {
        submit.hidden = true;
        notice.textContent = "Bu QR kodunda bireysel soru üretimi kapalı. Bilgisayarda Telefonda aç bölümünden bireysel çalışmaya izin veren yeni bir kod oluşturabilirsin.";
      }
    }).catch(() => {
      notice.textContent = "Telefon bağlantısını kontrol et. Gerekirse bilgisayardan QR kodunu yeniden okut.";
    });
  }
  setMode(initialMode);
  if (previous.focusNotes) area.focus({preventScroll:true});

  const fields = () => {
    const sourceText = area.value.trim();
    const goalText = goal.value.trim();
    if (activeMode === "topic") {
      const subject = subjectSelect.value.trim();
      const topic = topicCustom.value.trim() || topicSelect.value.trim();
      const grade = gradeSelect.value.trim();
      return {
        source_mode: "topic",
        subject,
        topic,
        goal: goalText || topic,
        ...(grade ? { grade_level: grade } : {}),
        ...(sourceText ? { source: sourceText } : {}),
        pages,
      };
    }
    return {
      source: sourceText,
      goal: goalText,
      ...(activeMode !== "text" && sourceOrigin ? { source_mode: sourceOrigin } : {}),
      pages,
    };
  };

  const go = async (input) => {
    if (!teacher) {
      if (!studyEnabled) throw Error("Bu bağlantıda bireysel soru üretimi açık değil.");
      try {
        return practice(await api("solo", workshopJob.buildPayload(input)), true);
      } catch (error) {
        if (error.status === 422 || error.status === 503) {
          $("createLesson").textContent = "Yeniden dene";
          throw Error("Sorular hazır değil. Seçimlerin ve notların bu sayfada duruyor. " + error.message);
        }
        throw error;
      }
    }
    return workshopJob.start(input);
  };

  page.querySelector("form").onsubmit = (e) => {
    e.preventDefault();
    const input = fields();
    if (activeMode === "topic" && (!input.subject || input.topic.length < 2)) {
      note.className = "error";
      note.textContent = "Lütfen bir ders ve konu seç veya özel konu yaz.";
      return;
    }
    if (input.goal.length < 3) {
      goal.focus();
      note.className = "error";
      note.textContent = "Öğrenme hedefini en az üç karakterle yaz.";
      return;
    }
    run(
      () => go(input),
      "Model soruları hazırlıyor ve yanıtları kontrol ediyor. Bu işlem birkaç dakika sürebilir.",
    );
  };
}

function preview(lesson, previous, envelope = {}) {
  const questionKeys = ["initial", "probe", "transfer"];
  if (lesson.plain) questionKeys.splice(1, 0, "plain");
  const tags = Object.entries(lesson.misconceptions ?? {});
  const input = (
    name,
    label,
    value,
    max = 520,
    optional = name.startsWith("tagHint") || name.startsWith("tagFollowUp"),
  ) =>
    `<label>${label}<textarea ${optional ? "" : "required"} maxlength="${max}" name="${name}">${escapeText(value)}</textarea></label>`;

  const extraTagFields = (item, i, id) => {
    const offers = (key) =>
      key in item || envelope.supported_fields?.includes(key);
    const hintField =
      item.hint || offers("hint") || offers("follow_up")
        ? input(
            "tagHint" + i,
            escapeText(id) + " · İpucu",
            item.hint ?? "",
            180,
            true,
          )
        : "";
    const followField = offers("follow_up")
      ? input(
          "tagFollowUp" + i,
          escapeText(id) + " · Takip sorusu",
          item.follow_up ?? "",
          520,
          true,
        )
      : "";
    return hintField + followField;
  };

  const summary = tags.length
    ? `<section class="tagSummary" aria-labelledby="tagTitle">
         <h3 id="tagTitle">Yanlış seçenek etiketleri</h3>
         <p>Bu etiketler olası yanılgılar için öğretmene öneridir. Öğrenci hakkında kesin bir tanı vermez.</p>
         ${tags
           .map(
             ([id, item], i) =>
               input("tagName" + i, escapeText(id) + " · Ad", item.ad, 180) +
               input(
                 "tagNote" + i,
                 escapeText(id) + " · Öğretmen notu",
                 item.note,
               ) +
               extraTagFields(item, i, id),
           )
           .join("")}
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
    `<small>02 / YAPAY ZEKÂ TASLAĞI</small><h2>İncele ve paylaş</h2>
  <p>Sınıf kodu bu etkinliğe özeldir. Yanıtları ve ipuçlarını yayımlamadan önce doğrula.</p>
  <button class="link" id="editSource">← Kaynağa dön</button>
  <form><label>Sınıf adı<input name="room" placeholder="Ör. 8-A" required maxlength="64"></label>
  ${input("skill", "Beceri", lesson.skill, 200)}
  ${lesson.plain ? `<p class="helper">İlk soruyu ve sade soruyu birlikte kontrol et. İkisi de aynı bilgiyi sormalı. Doğru yanıtları ve yanlış seçeneklerin etiketlerini karşılaştır.</p>` : ""}
  <p class="helper">İlk soru, takip sorusu ve yeni uygulama aynı beceriyi ölçmeli. Özellikle sözel sorularda anlamı ve istenen bilgiyi hedefle karşılaştır.</p>
  ${summary}
  ${questionKeys
    .map(
      (key) => `<fieldset data-step="${key}"><legend>${steps[key]}</legend>
  ${questionEvidence(lesson, key, previous, envelope)}
  ${input(key, "Soru", lesson[key].prompt)}
  <p class="reportWarning" role="status" hidden></p>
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
      ...lesson,
      skill: f.get("skill"),
      strategy: f.get("strategy"),
      foundation: f.get("foundation"),
    };
    if (lesson.misconceptions != null) {
      edited.misconceptions = Object.fromEntries(
        tags.map(([id, item], i) => {
          const entry = {
            ...item,
            ad: f.get("tagName" + i),
            note: f.get("tagNote" + i),
          };
          if (f.has("tagHint" + i)) {
            const h = f.get("tagHint" + i)?.trim();
            if (h) entry.hint = h;
            else delete entry.hint;
          }
          if (f.has("tagFollowUp" + i)) {
            const fu = f.get("tagFollowUp" + i)?.trim();
            if (fu) entry.follow_up = fu;
            else delete entry.follow_up;
          }
          return [id, entry];
        }),
      );
    }
    if (f.has("reading")) edited.reading = f.get("reading");
    for (const k of questionKeys) {
      edited[k] = {
        ...lesson[k],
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
      else delete edited[k].wrong_tags;
    }
    if (edited.plain) {
      edited.plain.correct = edited.initial.correct;
      edited.plain.wrong = edited.initial.wrong;
      if (edited.initial.wrong_tags)
        edited.plain.wrong_tags = edited.initial.wrong_tags;
      else delete edited.plain.wrong_tags;
    }
    if (envelope.generationId) {
      for (const k of questionKeys) {
        const refs = checks.references(k);
        if (refs) edited[k].source_refs = refs;
      }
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
          published(r);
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

function formatRecoveryMetric(d) {
  const r = d.recovery;
  if (typeof r === "number" && Number.isFinite(r)) {
    const pct = r <= 1 ? r * 100 : r;
    return "%" + Math.round(pct);
  }
  if (r && typeof r === "object" && Number.isInteger(r.eligible)) {
    if (!r.eligible) return "—";
    return (
      "%" +
      Math.round((100 * (r.successful || 0)) / r.eligible) +
      " (" +
      (r.successful || 0) +
      "/" +
      r.eligible +
      ")"
    );
  }
  const o = d.outcomes;
  if (
    o &&
    Number.isInteger(o.wrong_to_correct) &&
    Number.isInteger(o.wrong_to_wrong)
  ) {
    const eligible = o.wrong_to_correct + o.wrong_to_wrong;
    if (!eligible) return "—";
    return (
      "%" +
      Math.round((100 * o.wrong_to_correct) / eligible) +
      " (" +
      o.wrong_to_correct +
      "/" +
      eligible +
      ")"
    );
  }
  return "—";
}

function activeStepsHtml(d) {
  const active = d.active_steps;
  if (!active || typeof active !== "object" || Array.isArray(active)) return "";
  const entries = Object.entries(active);
  if (!entries.length) return "";
  return `<section class="activeSteps" aria-label="Şu anki aşama dağılımı">
    <h3>Şu anki aşama dağılımı</h3>
    <div class="activeStepList">${entries
      .map(
        ([k, count]) =>
          `<div class="activeStepPill"><span>${escapeText(steps[k] || reportSteps[k] || k)}</span><strong>${escapeText(count)}</strong></div>`,
      )
      .join("")}</div>
  </section>`;
}

function errorHistoryHtml(d) {
  const recent = d.error_history?.recent_errors ?? d.error_history;
  if (!Array.isArray(recent) || !recent.length) return "";
  const confidenceLabels = {
    sure: "Emin",
    unsure: "Kararsız",
    guess: "Tahmin",
  };
  return `<section class="errorHistory" aria-label="Hata geçmişi">
    <h3>Son hata geçmişi</h3>
    <ul class="errorHistoryList">${recent
      .map((item) => {
        const stepName =
          reportSteps[item.step] || steps[item.step] || item.step || "Adım";
        const tag = item.tag || item.misconception_id || item.id || "";
        const label =
          item.ad || item.tag_label || item.label || item.selected_option || item.choice || item.option || "";
        const conf = confidenceLabels[item.confidence] || item.confidence || "";
        const time = item.timestamp || item.at || item.created_at || "";
        return `<li><div>${tag ? `<span class="errorHistoryTag">${escapeText(tag)}</span>` : ""}<strong>${escapeText(stepName)}</strong>${label ? " · " + escapeText(label) : ""}</div><span>${escapeText([conf, time].filter(Boolean).join(" · "))}</span></li>`;
      })
      .join("")}</ul>
  </section>`;
}

function reportExtras(d) {
  const listened = Number.isInteger(d.listened)
    ? `<p class="listenCount"><strong>${d.listened}</strong> tamamlanan oturumda en az bir sorunun sesli okuması başladı.</p>`
    : "";
  const byStep = d.wrong_choices_by_step;
  const groups = [];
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

function renderReportLiveBody(d) {
  const started = Number(d.started) || 0;
  const completed = Number(d.completed) || 0;
  const inProgress =
    Number.isInteger(d.in_progress) ? d.in_progress : Math.max(0, started - completed);
  const transfer = Number(d.transfer) || 0;
  const confidentErrors = Number(d.confident_errors) || 0;
  const routes = d.routes || {};
  return `<div class="grid counts liveMetrics">${[
    ["Başlayan", started],
    ["Şu an çözen", inProgress],
    ["Tamamlanan", completed],
    ["Son soruda doğru", transfer + " / " + completed],
    ["Toparlanma oranı", formatRecoveryMetric(d)],
    ["Emin yanlış", confidentErrors],
  ]
    .map(
      ([label, n]) =>
        `<div class="metric">${escapeText(label)}<strong>${escapeText(n)}</strong></div>`,
    )
    .join("")}</div>
    ${activeStepsHtml(d)}
    ${[["reinforcement_test", "Pekiştirme testi"], ["personal_homework", "Kişisel ödev"]].map(([key, label]) => {
      const task = d.assignments?.[key];
      return task ? `<p><strong>${label}</strong> · ${Number(task.completed)} / ${Number(task.assigned)} görev tamamlandı · ${Number(task.correct)} / ${Number(task.answered)} yanıt doğru</p>` : "";
    }).join("")}
    ${outcomeReport(d)}
    <h3>Tamamlanan oturumların yolları</h3>
    ${Object.entries(paths)
      .filter(
        ([key]) =>
          key !== "reading" ||
          routes.reading != null ||
          d.listened != null ||
          d.wrong_choices_by_step != null ||
          Array.isArray(d.wrong_choices),
      )
      .map(
        ([k, v]) =>
          `<div class="row route ${k}">${v}<b id="${k}">${routes[k] || 0}</b></div>`,
      )
      .join("")}
    ${reportExtras(d)}
    ${errorHistoryHtml(d)}
    <p>${escapeText(d.initial || 0)} oturumda ilk yanıt doğruydu. ${escapeText(confidentErrors)} oturumda öğrenci emin olduğunu belirtti ancak yanlış yanıt verdi. Tekrar katılımlar ayrı sayılır.</p>`;
}

function extractAiText(res) {
  if (typeof res === "string") return res;
  if (!res || typeof res !== "object") return "";
  return (
    res.text ||
    res.content ||
    res.summary ||
    res.plan ||
    res.message ||
    res.hint ||
    res.explanation ||
    res.answer ||
    ""
  );
}

function renderTeacherAiResult(box, title, action, res) {
  if (res?.action !== action)
    throw Error("Yapay zekâ beklenen yanıtı döndürmedi. Tekrar deneyin.");
  box.hidden = false;
  box.classList.remove("isError");
  const nonemptyText = (value) => typeof value === "string" && Boolean(value.trim());
  if (action === "reteach") {
    if (!nonemptyText(res.text)) throw Error("Anlatım boş döndü. Tekrar deneyin.");
    box.innerHTML = `<h4>${escapeText(title)}</h4><p>${escapeText(res.text)}</p>`;
    return;
  }
  const questions = res.questions;
  const validQuestion = (q) =>
    q && nonemptyText(q.prompt) && nonemptyText(q.hint) &&
    Array.isArray(q.options) && q.options.length === 3 &&
    q.options.every(nonemptyText) &&
    new Set(q.options.map((opt) => opt.trim().toLocaleLowerCase("tr-TR"))).size === 3 &&
    Number.isInteger(q.correct_index) && q.correct_index >= 0 && q.correct_index < q.options.length;
  if (!nonemptyText(res.draft_id) || !Array.isArray(questions) ||
      !questions.length || !questions.every(validQuestion)) {
    throw Error("Soru taslağı geçersiz. Yeniden oluşturun.");
  }
  const audience = action === "personal_homework"
    ? "Ödev, gönderdiğiniz anda yanlış yanıtı olan öğrencilere atanır. Daha sonra hata yapanlar için yeniden ödev oluşturun."
    : "Test mevcut öğrenci oturumlarına atanır.";
  box.innerHTML = `<h4>${escapeText(title)} · Önizleme</h4><p>${audience}</p>
    ${questions.map((q, i) => `<article class="assignmentPreview miniPracticeCard">
      <p><strong>${i + 1}. ${escapeText(q.prompt)}</strong></p>
      <ul>${q.options.map((o) => `<li>${escapeText(o)}</li>`).join("")}</ul>
      <p><strong>Doğru yanıt:</strong> ${escapeText(q.options[q.correct_index])}</p>
      <p><strong>İpucu:</strong> ${escapeText(q.hint)}</p>
      ${q.focus ? `<p><strong>Odak:</strong> ${escapeText(q.focus)}</p>` : ""}
    </article>`).join("")}
    <p>Soruları ve doğru yanıtları kontrol ettikten sonra gönderin.</p>
    <button type="button" id="approveAssignment">Onayla ve gönder</button>
    <p id="assignmentSendStatus" role="status"></p>`;
}

async function report() {
  const { code, key } = room(),
    path = "rooms/" + encodeURIComponent(code),
    insightsPath = path + "?include_insights=true",
    headers = { "X-Owner": key };
  const d = await api(insightsPath, undefined, headers);
  let liveEnabled = true;
  let reportPollInFlight = false;

  view(
    "Öğretmen",
    `<div class="row reportHeading">
      <small>CANLI SINIF RAPORU</small>
      <div class="reportActions">
        <button type="button" id="liveRefreshToggle" class="liveToggle" aria-pressed="true"><span class="liveDot" aria-hidden="true"></span>Canlı yenileme: Açık</button>
        <button type="button" id="refresh" class="alt">Sonuçları yenile</button>
      </div>
    </div>
    <h2>${escapeText(d.name)} · ${escapeText(d.skill)}</h2>
    <p class="liveMeta" id="lastUpdated">Son güncelleme: ${escapeText(new Date().toLocaleTimeString("tr-TR"))}</p>
    ${codeCard(code)}
    <div id="reportLiveBody">${renderReportLiveBody(d)}</div>
    <section class="teacherAiPanel" aria-labelledby="teacherAiTitle">
      <h3 id="teacherAiTitle">Yapay Zekâ Öğretmen Desteği</h3>
      <p class="helper">Sınıfın yanılgılarına göre anlatım, pekiştirme testi veya kişisel ödev hazırla.</p>
      <div class="aiAssistActions">
        <button type="button" id="btnAiReteach">Eksik konuyu tekrar anlat</button>
        <button type="button" id="btnAiReinforcement">Pekiştirme testi oluştur</button>
        <button type="button" id="btnAiHomework">Kişisel ödev ver</button>
      </div>
      <div id="teacherAiBox" class="aiAssistBox" aria-live="polite" hidden></div>
    </section>
    ${reportWarning()}
    <button class="danger" id="close">Sınıfı sil</button>`,
  );

  bindCopy(code);

  const liveBody = $("reportLiveBody");
  const lastUpdated = $("lastUpdated");
  const liveToggle = $("liveRefreshToggle");

  async function refreshInPlace(manual = false) {
    if (!document.body.contains(liveBody)) {
      return;
    }
    if (reportPollInFlight) return;
    reportPollInFlight = true;
    try {
      const fresh = await api(insightsPath, undefined, headers);
      if (!document.body.contains(liveBody)) {
        return;
      }
      liveBody.innerHTML = renderReportLiveBody(fresh);
      lastUpdated.textContent =
        "Son güncelleme: " + new Date().toLocaleTimeString("tr-TR");
    } catch (err) {
      if (manual) throw err;
    } finally {
      reportPollInFlight = false;
    }
  }

  function syncLivePolling() {
    stopLiveReport();
    liveToggle.setAttribute("aria-pressed", String(liveEnabled));
    liveToggle.innerHTML =
      '<span class="liveDot" aria-hidden="true"></span>' +
      (liveEnabled ? "Canlı yenileme: Açık" : "Canlı yenileme: Kapalı");
    if (liveEnabled) {
      reportPollTimer = setInterval(() => {
        void refreshInPlace(false);
      }, 3000);
    }
  }

  liveToggle.onclick = () => {
    liveEnabled = !liveEnabled;
    syncLivePolling();
  };

  const refreshButton = $("refresh");
  refreshButton.onclick = async () => {
    refreshButton.disabled = true;
    note.textContent = "";
    try {
      await refreshInPlace(true);
    } catch (err) {
      if (refreshButton.isConnected) {
        note.className = "error";
        note.textContent = err.message;
      }
    } finally {
      refreshButton.disabled = false;
    }
  };

  const teacherButtons = [
    [$("btnAiReteach"), "reteach", "Eksik konuyu tekrar anlat"],
    [$("btnAiReinforcement"), "reinforcement_test", "Pekiştirme testi oluştur"],
    [$("btnAiHomework"), "personal_homework", "Kişisel ödev ver"],
  ];
  const teacherAiBox = $("teacherAiBox");
  let teacherBusy = false;
  const setTeacherAiBusy = (busy) => {
    teacherBusy = busy;
    teacherAiBox.setAttribute("aria-busy", String(busy));
    for (const [btn] of teacherButtons) btn.disabled = busy;
  };
  for (const [btn, action, title] of teacherButtons) {
    btn.onclick = async () => {
      if (teacherBusy) return;
      setTeacherAiBusy(true);
      teacherAiBox.hidden = false;
      teacherAiBox.classList.remove("isError");
      teacherAiBox.innerHTML = `<p>${escapeText(title)} hazırlanıyor…</p>`;
      try {
        const res = await api(
          "ai-assist",
          { action, room_code: code },
          headers,
        );
        if (!teacherAiBox.isConnected) return;
        renderTeacherAiResult(teacherAiBox, title, action, res);
        const approve = teacherAiBox.querySelector("#approveAssignment");
        if (approve) {
          const status = teacherAiBox.querySelector("#assignmentSendStatus");
          let assigned = false;
          approve.onclick = async () => {
            if (teacherBusy || assigned) return;
            setTeacherAiBusy(true);
            approve.disabled = true;
            status.textContent = "Görevler atanıyor…";
            try {
              const result = await api("assign", { room_code: code, draft_id: res.draft_id }, headers);
              assigned = true;
              status.textContent = `${result.assigned} oturuma gönderildi.`;
            } catch (err) {
              status.textContent = err.message;
            } finally {
              approve.disabled = assigned;
              setTeacherAiBusy(false);
            }
          };
        }
      } catch (err) {
        if (!teacherAiBox.isConnected) return;
        teacherAiBox.hidden = false;
        teacherAiBox.classList.add("isError");
        teacherAiBox.innerHTML = `<p>${escapeText(err?.message || "Yapay zekâ öğretmen desteği şu anda kullanılamıyor.")}</p>`;
      } finally {
        setTeacherAiBusy(false);
      }
    };
  }

  $("close").onclick = () => {
    if (confirm("Etkinlik ve oturum sonuçları silinsin mi?")) {
      stopLiveReport();
      run(async () => {
        await api(path, undefined, headers, "DELETE");
        remember(null);
        home();
      });
    }
  };

  syncLivePolling();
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

function published(result) {
  remember(result);
  view(
    "Öğretmen",
    `<small>03 / YAYIN · YAPAY ZEKÂ TASLAĞI</small><h2>Etkinlik sınıfa açıldı</h2>
    ${codeCard(result.code)}
    <p>Öğrenciler atölyede “Kodla katıl” seçeneğine bu kodu girer.</p>
    ${reportWarning()}
    <button id="openReport">Sınıf raporunu aç →</button>`,
  );
  bindCopy(result.code);
  $("openReport").onclick = () => run(report, "Rapor açılıyor…");
}

function renderStudentAiResult(box, action, res) {
  box.hidden = false;
  box.classList.remove("isError");
  const titles = {
    explain_simpler: "Daha basit anlatım",
    extra_hint: "Ek ipucu",
    similar_question: "Benzer alıştırma sorusu",
  };
  const title = escapeText(res?.title || titles[action] || "Yapay zekâ desteği");

  if (action === "similar_question" && res?.question && typeof res.question === "object") {
    const q = res.question;
    let options = [];
    let correctIndex = -1;
    if (Array.isArray(q.options) && q.options.length) {
      options = q.options.map((o) => String(o));
      if (Number.isInteger(q.correct_index)) {
        correctIndex = q.correct_index;
      } else if (typeof q.correct === "string") {
        correctIndex = options.indexOf(q.correct);
      } else if (typeof q.answer === "string") {
        correctIndex = options.indexOf(q.answer);
      }
    } else if (q.correct) {
      options = [String(q.correct), ...(Array.isArray(q.wrong) ? q.wrong.map(String) : [])];
      correctIndex = 0;
    }
    box.innerHTML = `<div class="miniPracticeCard">
      <h4>${title}</h4>
      <p><strong>${escapeText(q.prompt || "")}</strong></p>
      <div class="miniPracticeOptions">${options
        .map(
          (opt, idx) =>
            `<button type="button" class="miniOption" data-idx="${idx}">${escapeText(opt)}</button>`,
        )
        .join("")}</div>
      <div class="miniFeedback" hidden></div>
    </div>`;
    const feedbackEl = box.querySelector(".miniFeedback");
    const buttons = [...box.querySelectorAll(".miniOption")];
    buttons.forEach((btn) => {
      btn.onclick = () => {
        const picked = Number(btn.dataset.idx);
        buttons.forEach((b) => {
          b.disabled = true;
          const bIdx = Number(b.dataset.idx);
          if (correctIndex >= 0 && bIdx === correctIndex) b.classList.add("isCorrect");
        });
        const isCorrect = correctIndex >= 0 && picked === correctIndex;
        if (correctIndex >= 0 && !isCorrect) btn.classList.add("isWrong");
        feedbackEl.hidden = false;
        const explanation = q.explanation ? " " + escapeText(q.explanation) : "";
        feedbackEl.innerHTML =
          correctIndex >= 0
            ? (isCorrect
                ? "<strong>Doğru!</strong>"
                : "<strong>Tekrar kontrol et.</strong> Doğru yanıt: " +
                  escapeText(options[correctIndex])) + explanation
            : (q.explanation
                ? escapeText(q.explanation)
                : "Seçimin kaydedildi. Adımları kontrol edebilirsin.");
      };
    });
    return;
  }

  const text = extractAiText(res);
  const items = Array.isArray(res?.steps) ? res.steps : [];
  let html = `<h4>${title}</h4>`;
  if (text) html += `<p>${escapeText(text)}</p>`;
  if (items.length) {
    html +=
      "<ol>" + items.map((s) => `<li>${escapeText(s)}</li>`).join("") + "</ol>";
  }
  if (!text && !items.length) {
    html += `<p>Yapay zekâ desteği şu an metin döndürmedi. Tekrar deneyebilirsin.</p>`;
  }
  box.innerHTML = html;
}

function bindStudentAiButtons(attemptId) {
  const box = $("aiAssistBox");
  if (!box || !attemptId) return;
  const actions = [
    ["btnAiSimpler", "explain_simpler", "Daha basit anlatım hazırlanıyor…"],
    ["btnAiHint", "extra_hint", "Ek ipucu hazırlanıyor…"],
    ["btnAiPractice", "similar_question", "Benzer alıştırma sorusu hazırlanıyor…"],
  ];
  const buttons = actions.map(([id]) => $(id)).filter(Boolean);
  const setBusy = (busy) => {
    for (const btn of buttons) btn.disabled = busy;
  };
  for (const [id, action, loadingMsg] of actions) {
    const btn = $(id);
    if (!btn) continue;
    btn.onclick = async () => {
      setBusy(true);
      box.hidden = false;
      box.classList.remove("isError");
      box.innerHTML = `<p>${escapeText(loadingMsg)}</p>`;
      try {
        const res = await api(
          "ai-assist",
          { action },
          { "X-Attempt": attemptId },
        );
        if (box.isConnected) renderStudentAiResult(box, action, res);
      } catch (err) {
        if (!box.isConnected) return;
        box.hidden = false;
        box.classList.add("isError");
        box.innerHTML = `<p>${escapeText(err?.message || "Yapay zekâ desteği şu anda kullanılamıyor. Soruya devam edebilirsin.")}</p>`;
      } finally {
        setBusy(false);
      }
    };
  }
}

function assignmentPanel() {
  return `<section class="teacherAiPanel" aria-labelledby="assignmentsTitle">
    <h3 id="assignmentsTitle">Sana özel görevler</h3>
    <p class="helper">Öğretmeninin gönderdiği test ve ödevleri kontrol et. Bu sekmeyi kapatırsan görevlerine erişimin sona erer.</p>
    <button type="button" id="checkAssignments" class="alt">Görevlerimi kontrol et</button>
    <p id="assignmentStatus" role="status"></p>
    <div id="assignmentList" aria-live="polite"></div>
  </section>`;
}

function bindAssignments(attemptId) {
  const check = $("checkAssignments");
  const list = $("assignmentList");
  const status = $("assignmentStatus");
  const headers = { "X-Attempt": attemptId };
  let busy = false;
  let items = [];

  function setBusy(value) {
    busy = value;
    check.disabled = value;
    list.setAttribute("aria-busy", String(value));
    for (const btn of list.querySelectorAll(".miniOption"))
      btn.disabled = value || btn.dataset.answered === "true";
  }

  function renderItems() {
    list.innerHTML = items.length ? items.map((item, index) => `
      <article class="assignmentPreview miniPracticeCard">
        <h4><span>${escapeText(item.title)}</span>${item.level ? ` · <span class="assignmentLevel">${escapeText(item.level)}</span>` : ""}</h4>
        <p><strong>${escapeText(item.prompt)}</strong></p>
        ${item.hint ? `<p><strong>İpucu:</strong> ${escapeText(item.hint)}</p>` : ""}
        <div class="miniPracticeOptions">${item.options.map((option, choice) =>
          `<button type="button" class="miniOption" data-item="${index}" data-choice="${choice}" data-answered="${Boolean(item.answered)}" ${item.answered || busy ? "disabled" : ""}>${escapeText(option)}</button>`,
        ).join("")}</div>
        ${item.answered ? `<div class="miniFeedback">${item.correct === true ? "Doğru!" : item.correct === false ? "Yanlış. İpucunu yeniden incele." : "Yanıtın kaydedildi."}</div>` : ""}
      </article>`).join("") : "<p>Henüz görev atanmadı.</p>";
    for (const button of list.querySelectorAll(".miniOption"))
      button.onclick = () => submitAnswer(items[Number(button.dataset.item)], Number(button.dataset.choice));
  }

  async function loadItems() {
    const result = await api("assignments", undefined, headers);
    if (!list.isConnected) return;
    items = result.items;
    renderItems();
  }

  async function submitAnswer(item, choice) {
    if (busy || item.answered) return;
    setBusy(true);
    status.textContent = "Yanıt gönderiliyor…";
    try {
      const result = await api("assignments/answer", { id: item.id, choice }, headers);
      if (!list.isConnected) return;
      item.answered = true;
      item.correct = result.correct;
      renderItems();
      await loadItems();
      status.textContent = "";
    } catch (err) {
      status.textContent = err.message;
    } finally {
      setBusy(false);
    }
  }

  check.onclick = async () => {
    if (busy) return;
    setBusy(true);
    status.textContent = "Görevlerin kontrol ediliyor…";
    try {
      await loadItems();
      status.textContent = "";
    } catch (err) {
      status.textContent = err.message;
    } finally {
      setBusy(false);
    }
  };
}

function practice(d, solo = false) {
  const f = d.feedback;
  const needsSupport = f && (!f.correct || f.support || f.hint);
  const feedback = f
    ? `<section id="personalHintPanel" class="notice personalHintScreen ${needsSupport ? "needsSupport" : "positiveFeedback"}" aria-labelledby="personalHintTitle">
        <small>SANA ÖZEL İPUCU VE ÖĞRENME DESTEĞİ</small>
        <h3 id="personalHintTitle">${f.correct ? "Doğru yanıt" : "Bir kez daha bakalım"}</h3>
        ${f.note ? `<p class="feedbackNote">${escapeText(f.note)}</p>` : ""}
        ${f.hint ? `<aside class="personalHint"><small>SANA ÖZEL İPUCU</small><p>${escapeText(f.hint)}</p></aside>` : ""}
        ${f.support ? `<div class="support ${escapeText(f.route || "")}"><small>YANITLARINA GÖRE ÖNERİ</small><b>${escapeText(paths[f.route] || f.route || "")}</b><br>${escapeText(f.support)}</div>` : ""}
        ${d.step !== "done" ? `<div class="aiAssistActions" role="group" aria-label="Yapay zekâ öğrenme desteği">
          <button type="button" id="btnAiSimpler">Daha basit anlat</button>
          <button type="button" id="btnAiHint">Ek ipucu ver</button>
          <button type="button" id="btnAiPractice">Benzer soru üret</button>
        </div>
        <div id="aiAssistBox" class="aiAssistBox" aria-live="polite" hidden></div>` : ""}
      </section>`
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
    <p>${escapeText(d.suggestion)} Bu kısa çalışma tek başına kalıcı öğrenmeyi göstermez.</p>
    ${!solo ? assignmentPanel() : ""}
    <button id="again">Başlangıca dön</button>`,
    );
    if (!solo) {
      try { sessionStorage.setItem("payda:completed", d.id); } catch {}
      bindAssignments(d.id);
    }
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
  bindStudentAiButtons(d.id);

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

$("brand").onclick = () => location.assign("/");
// Only public catalog labels and grade travel in links. Keys stay in this tab.
function startWorkshop() {
  const query = new URLSearchParams(location.search);
  const mode = query.get("mod");
  if (mode === "katil" || mode === "gorev") return join(mode === "gorev");
  if (mode === "konu") {
    const topic = query.get("konu");
    return source(false, {
      source_mode: "topic", subject: query.get("ders"), topic,
      grade_level: query.get("sinif"), custom: !topic,
    });
  }
  if (["dosya", "kamera", "metin"].includes(mode))
    return source(false, {source_mode: mode === "kamera" ? "camera" : "pdf", focusNotes: mode === "metin"});
  if (!paired && workshopJob.restore()) return;
  if (mode === "ogretmen") return paired ? location.replace("/?alan=ogretmen") : source(true);
  home();
}
startWorkshop();
