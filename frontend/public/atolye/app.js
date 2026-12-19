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
const room = () => JSON.parse(sessionStorage.getItem("payda:room") || "null");
let waiting = false;
async function run(action, message = "İşleniyor…") {
  if (waiting) return;
  waiting = true;
  note.textContent = message;
  document.querySelectorAll("button").forEach((b) => (b.disabled = true));
  try {
    await action();
    note.textContent = "";
  } catch (e) {
    note.textContent = e.message;
    note.scrollIntoView({ block: "nearest" });
  } finally {
    waiting = false;
    document.querySelectorAll("button").forEach((b) => (b.disabled = false));
  }
}
async function api(
  path,
  body,
  headers = {},
  method = body === undefined ? "GET" : "POST",
) {
  const response = await fetch("/api/v1/learn/" + path, {
    method,
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.detail || "İşlem tamamlanamadı.");
  return data;
}
function view(title, html) {
  note.textContent = "";
  page.innerHTML = `<nav><button class="link" id="back">← Başlangıç</button><b>${title}</b></nav><section class="sheet">${html}</section>`;
  $("back").onclick = home;
  scrollTo(0, 0);
}
function home() {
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
    `<h2>Sınıfına katıl</h2><form><label>Etkinlik kodu<input required id="code" maxlength="8" pattern="[A-Fa-f0-9]{8}" placeholder="8 karakterli kod" autocomplete="off"></label><button>Başla →</button></form>`,
  );
  page.querySelector("form").onsubmit = (e) => {
    e.preventDefault();
    run(async () =>
      practice(await api("rooms/" + $("code").value + "/join", {})),
    );
  };
}
function source(teacher) {
  view(
    teacher ? "Öğretmen" : "Bireysel çalışma",
    `<small>01 / KAYNAK</small><h2>Bugün ne çalışıyoruz?</h2>
  <p>Yapay zekâ üç soru hazırlar. Yanıtlar hatalı olabilir. Kişisel bilgi içermeyen ders notları kullan.</p>
  <form><label>Öğrenme hedefi<input required minlength="3" maxlength="200" id="goal" placeholder="Ör. Girdi ve çıktıları ayırt etme"></label>
  <label>Ders notu<textarea required minlength="3" maxlength="4500" rows="5" id="source" placeholder="İlgili bölümü buraya yaz veya dosyadan aktar."></textarea></label>
  <label>Dosyadan aktar<input type="file" accept=".pdf,.jpg,.jpeg,.png,.txt,.webp" id="file"></label>
  <div class="row"><button>Yapay zekâ ile hazırla</button><button type="button" id="example" class="alt">Hazır yüzde örneğini kullan</button></div></form>`,
  );
  $("file").onchange = () =>
    run(async () => {
      if (!$("file").files[0]) return;
      const fd = new FormData();
      fd.append("file", $("file").files[0]);
      const r = await fetch("/api/documents/extract", {
        method: "POST",
        body: fd,
      });
      const d = await r.json();
      if (!r.ok) throw Error(d.detail);
      const text = d.pages.map((p) => p.text).join("\n");
      $("source").value = text;
      if (text.length > 4500)
        throw Error(
          "Kaynak 4500 karakteri aşıyor. İlgili bölümü seçip metni kısalt.",
        );
      if (d.warnings?.length)
        throw Error("Metni kontrol et. " + d.warnings.join(" "));
    });
  const go = async (body) =>
    teacher
      ? preview(await api(body ? "draft" : "example", body), !!body)
      : practice(await api("solo", body ?? null));
  $("example").onclick = () => run(() => go());
  page.querySelector("form").onsubmit = (e) => {
    e.preventDefault();
    run(
      () => go({ source: $("source").value, goal: $("goal").value }),
      "Model soruları hazırlıyor. Bu işlem bir dakika sürebilir.",
    );
  };
}
function preview(lesson, ai) {
  const input = (name, label, value, max = 520) =>
    `<label>${label}<textarea required maxlength="${max}" name="${name}">${escapeText(value)}</textarea></label>`;
  view(
    "Öğretmen",
    `<small>02 / ${ai ? "YAPAY ZEKÂ TASLAĞI" : "HAZIR ÖRNEK"}</small><h2>İncele ve paylaş</h2>
  <p>Sınıf kodu bu etkinliğe özeldir. Yanıtları ve ipuçlarını yayımlamadan önce doğrula.</p>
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
  <label><input type="checkbox" required> Soruları, yanıtları ve açıklamaları kontrol ettim.</label>
  <button>Onayla ve sınıf kodu oluştur</button></form>`,
  );
  page.querySelector("form").onsubmit = (e) => {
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
        approved: true,
      });
      sessionStorage.setItem("payda:room", JSON.stringify(r));
      await report();
    });
  };
}
async function report() {
  const { code, key } = room(),
    path = "rooms/" + code,
    headers = { "X-Owner": key };
  const d = await api(path, undefined, headers);
  view(
    "Öğretmen",
    `<small>SINIF RAPORU</small><h2>${escapeText(d.name)} · ${escapeText(d.skill)}</h2>
    <div class="notice row"><div>Etkinlik kodu<b class="code" id="code">${code}</b></div><button id="copy">Kodu kopyala</button></div>
    <p>Öğrenci aynı bilgisayarda ayrı bir sekmeden kodla katılabilir. Yönetim anahtarı bu sekmede saklanır. Sekmeyi kapatırsan veya yeni sınıf açarsan bu rapora erişimini kaybedersin.</p>
    <div class="grid">${[
      ["Tamamlanan", d.completed + " / " + d.started],
      ["İlk doğru", d.initial],
      ["Son doğru", d.transfer],
    ]
      .map(([a, b]) => `<div class="metric">${a}<strong>${b}</strong></div>`)
      .join("")}</div>
    <h3>İzlenen yollar</h3>${Object.entries(paths)
      .map(([k, v]) => `<p class="row">${v}<b>${d.routes[k] || 0}</b></p>`)
      .join("")}
    <p>İlk yanıtından emin olup yanlış yapan oturum sayısı <b>${d.confident_errors}</b>. Sayılar tamamlanan oturumlara aittir. Tekrar katılımlar ayrı sayılır.</p>
    <div class="row"><button id="refresh">Sonuçları yenile</button><button class="danger" id="close">Sınıfı sil</button></div>`,
  );
  $("copy").onclick = () =>
    run(async () => {
      await navigator.clipboard.writeText(code);
      $("copy").textContent = "Kopyalandı";
    });
  $("refresh").onclick = () => run(report);
  $("close").onclick = () => {
    if (confirm("Etkinlik ve oturum sonuçları silinsin mi?"))
      run(async () => {
        await api(path, undefined, headers, "DELETE");
        sessionStorage.removeItem("payda:room");
        home();
      });
  };
}
function practice(d) {
  const f = d.feedback;
  const feedback = f
    ? `<div class="notice"><h3>${f.correct ? "Doğru yanıt" : "Bir kez daha bakalım"}</h3>${escapeText(f.note)}${f.support ? `<hr><b>${paths[f.route]}</b><br>${escapeText(f.support)}` : ""}</div>`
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
    <form>${d.question.options.map((o, i) => `<label class="pick"><input required type="radio" name="option" value="${i}">${escapeText(o)}</label>`).join("")}
    <label>Yanıtından ne kadar eminsin?<select required name="confidence"><option value="">Seç</option><option value="sure">Eminim</option><option value="unsure">Kararsızım</option><option value="guess">Tahmin ettim</option></select></label><button>Yanıtla →</button></form>`,
  );
  page.querySelector("form").onsubmit = (e) => {
    e.preventDefault();
    const data = new FormData(e.target);
    run(async () =>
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
    );
  };
}
$("brand").onclick = home;
home();
