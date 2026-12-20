const { chromium, webkit, devices } = require("playwright");
const { execFileSync } = require("node:child_process");
const assert = require("node:assert/strict");
const path = require("node:path");
const url = process.env.PAYDA_WORKSHOP || "http://127.0.0.1:8231/atolye/";
const out = process.env.PAYDA_SHOTS;
const shot = async (p, name) => {
  if (out)
    await p.screenshot({
      path: path.join(out, "atolye-" + name + ".png"),
      scale: "css",
      fullPage:
        name.startsWith("sessions-") ||
        name.startsWith("steps-") ||
        name.startsWith("extended-"),
    });
};
const button = (p, name) => p.getByRole("button", { name });
const goal = "Ardışık yüzde değişimlerinde yeni tutarı hesaplama";
const pages = ["Yüzde ve fiyat", "200 TL üzerinden %20 zam ve %10 indirim."];
const exampleLesson = require("../examples/percentage_misconceptions.json").lesson;
const fixtureSource = exampleLesson.initial.prompt + " " + exampleLesson.initial.explanation;
async function pdf(p) {
  const buffer = execFileSync(process.env.PAYDA_PYTHON || "python", [
    "-c",
    `import sys, io, json
from reportlab.pdfgen.canvas import Canvas
f=io.BytesIO()
c=Canvas(f)
for line in json.loads(sys.argv[1]):
 c.drawString(50,700,line)
 c.showPage()
c.save()
sys.stdout.buffer.write(f.getvalue())`,
    JSON.stringify(pages),
  ]);
  await p
    .locator("#file")
    .setInputFiles({ name: "yuzde.pdf", mimeType: "application/pdf", buffer });
  await p
    .locator("#fileInfo")
    .getByText(/2 sayfa/)
    .waitFor();
  assert.equal(await p.locator("#source").inputValue(), pages.join("\n\n"));
  const text =
    pages.join("\n\n") +
    " İlk işlemden sonra yeni fiyat üzerinden yüzde hesaplanır. Örnek: 100 TL yüzde 20 zam ile 120 TL, ardından yüzde 10 indirim ile 108 TL olur.";
  await p.locator("#source").fill(text);
  await p.locator("#goal").fill(goal);
  return text;
}
async function publish(p, name) {
  if ((await p.locator('[name="room"]').inputValue()) !== name)
    await p.locator('[name="room"]').fill(name);
  await p.getByRole("checkbox").check();
  await button(p, /Onayla/).click();
  await p.locator("#openReport").waitFor();
  return p.locator("#code").innerText();
}
async function draft(p, source) {
  const sent = p.waitForRequest((r) => r.url().endsWith("/learn/draft"));
  await button(p, /Yapay zekâ ile hazırla/).click();
  assert.deepEqual((await sent).postDataJSON(), { source, goal });
}
async function fixtureDraft(p, source = fixtureSource) {
  await p.fill("#source", source);
  await p.fill("#goal", goal);
  await p.route("**/learn/draft", (r) => r.fulfill({ json: exampleLesson }), { times: 1 });
  await draft(p, source);
  await p.locator('[name="initial"]').waitFor();
}
async function live(p) {
  await p.goto(url);
  await p.click("#mode0");
  const text = await pdf(p);
  await shot(p, "pdf");
  const start = Date.now();
  const result = p.waitForResponse((r) => r.url().endsWith("/learn/draft"), {
    timeout: 430000,
  });
  await draft(p, text);
  const response = await result;
  const lesson = await response.json();
  console.log(response.status(), Date.now() - start, JSON.stringify(lesson));
  if (!response.ok()) {
    assert.equal(await p.locator("#source").inputValue(), text);
    throw Error(
      `Live generation failed (${response.status()}): ${lesson.detail}`,
    );
  }
  await p.locator('[name="initial"]').waitFor();
  await shot(p, "live");
}
// Use only on a disposable local server. No generated content goes to a real class.
async function liveExtended(p) {
  await p.goto(url);
  await p.click("#mode0");
  const source = [
    "200 TL’nin %20 oranındaki kısmı kaç TL? (40 TL, 20 TL, 80 TL)",
    "100 TL’nin %15’i kaç TL? (15 TL, 5 TL, 25 TL)",
    "300 TL’nin %10’u kaç TL? (30 TL, 10 TL, 60 TL)",
  ].join("\n");
  await p.fill(
    "#goal",
    "Matematikte yüzde hesabı. Her sorunun cevabı TL cinsinden tek bir sayıdır.",
  );
  await p.fill("#source", source);
  const start = Date.now();
  const pending = p.waitForResponse("**/learn/draft", { timeout: 430000 });
  await button(p, /Yapay zekâ ile hazırla/).click();
  const response = await pending;
  const lesson = await response.json();
  console.log("LIVE", response.status(), Date.now() - start, "ms");
  if (!response.ok()) {
    assert.equal(await p.inputValue("#source"), source);
    throw Error(lesson.detail);
  }
  assert(lesson.plain?.prompt && lesson.reading && lesson.misconceptions);
  assert.notEqual(lesson.initial.prompt, lesson.plain.prompt);
  assert.deepEqual(lesson.initial.wrong, lesson.plain.wrong);
  assert.deepEqual(lesson.initial.wrong_tags, lesson.plain.wrong_tags);
  assert.equal(lesson.initial.correct, lesson.plain.correct);
  for (const step of ["initial", "plain", "probe", "transfer"]) {
    const question = lesson[step];
    assert.equal(new Set(question.wrong_tags).size, 2);
    for (const [i, id] of question.wrong_tags.entries()) {
      assert(lesson.misconceptions[id]?.ad && lesson.misconceptions[id].note);
      assert.equal(await p.inputValue("[name=" + step + "Tag" + i + "]"), id);
      assert.equal(
        await p.inputValue("[name=" + step + i + "]"),
        question.wrong[i],
      );
    }
    console.log(step, question.prompt, question.correct, question.wrong_tags);
    // Simulate teacher review of these three specific math questions.
    const field = p.locator("[name=" + step + "]");
    const warning = field
      .locator("xpath=ancestor::fieldset")
      .locator(".reportWarning");
    if (await warning.isVisible()) {
      const reviewed = {
        initial: "200 TL tutarındaki paranın %20 oranındaki kısmı kaç TL olur?",
        plain: "200 TL’nin %20’si kaç TL?",
        probe: "100 TL’nin %15’i kaç TL?",
        transfer: "300 TL’nin %10’u kaç TL?",
      };
      // Direct percentage questions accept amounts only. Keep option order and tags.
      const amount = (value) => {
        const last = [...value.matchAll(/(\d+)\s*TL\b/gi)].at(-1);
        assert(last, "Missing TL amount in " + value);
        return last[1] + " TL";
      };
      const expected = {
        initial: "40 TL",
        plain: "40 TL",
        probe: "15 TL",
        transfer: "30 TL",
      };
      assert.equal(amount(question.correct), expected[step]);
      question.correct = amount(question.correct);
      question.wrong = question.wrong.map(amount);
      assert.equal(new Set([question.correct, ...question.wrong]).size, 3);
      if (step !== "plain") await p.fill("[name=" + step + "correct]", question.correct);
      for (const [i, option] of question.wrong.entries())
        if (step !== "plain") await p.fill("[name=" + step + i + "]", option);
      question.prompt = reviewed[step];
      await field.fill(question.prompt);
      await warning.waitFor({ state: "hidden" });
    }
  }
  await p.getByRole("checkbox").check();
  const tag = Object.keys(lesson.misconceptions)[0];
  lesson.misconceptions[tag].note =
    "Öğrenciden bu seçeneği nasıl bulduğunu anlatmasını isteyin.";
  await p.fill("[name=tagNote0]", lesson.misconceptions[tag].note);
  assert.equal(await p.getByRole("checkbox").isChecked(), false);
  lesson.reading += " Soruda istenen tutarı belirle.";
  await p.fill("[name=reading]", lesson.reading);
  await fits(p);
  await shot(p, "extended-live");
  const sent = p.waitForRequest("**/learn/publish");
  const code = await publish(p, "Yerel model denemesi");
  assert.deepEqual((await sent).postDataJSON().lesson, lesson);
  await p.click("#openReport");
  await p.locator("#refresh").waitFor();
  const student = await p
    .context()
    .browser()
    .newPage({ hasTouch: true, viewport: { width: 360, height: 800 } });
  student.setDefaultTimeout(8500);
  try {
    await student.goto(url);
    await student.click("#mode1");
    await student.fill("#code", code);
    await button(student, /^Başla →/).click();
    for (const [key, answer] of [
      ["initial", lesson.initial.wrong[0]],
      ["plain", lesson.plain.correct],
      ["transfer", lesson.transfer.correct],
    ]) {
      await student
        .getByRole("heading", { name: lesson[key].prompt, exact: true })
        .waitFor();
      if (key === "transfer")
        assert(
          (await student.locator(".support.reading").innerText()).includes(
            lesson.reading,
          ),
        );
      await student.getByText(answer, { exact: true }).click();
      await student.locator("select").selectOption("sure");
      await submit(student);
    }
    await student.locator("#again").waitFor();
    await p.click("#refresh");
    await p.getByText("1 / 1", { exact: true }).waitFor();
    assert.equal(await p.locator("#reading").innerText(), "1");
    assert.equal(
      await p.locator(".wrongReport li span").innerText(),
      lesson.initial.wrong_tags[0],
    );
    await shot(p, "extended-report");
    console.log(
      "PASS live draft, teacher edits, publish, reading and step report",
    );
  } finally {
    await student.close();
    p.once("dialog", (d) => d.accept());
    await p.click("#close");
    await p.locator("#mode0").waitFor();
  }
}
const recording = process.env.PAYDA_RECORD;
const pause = (ms) =>
  recording ? new Promise((r) => setTimeout(r, ms)) : Promise.resolve();
const timeline = {};
function capture(width, height) {
  const viewport = { width, height };
  return {
    viewport,
    ...(recording ? { recordVideo: { dir: recording, size: viewport } } : {}),
  };
}
async function attempts(p) {
  const source = await pdf(p);
  for (const [name, buffer] of [
    ["empty.txt", Buffer.alloc(0)],
    ["broken.pdf", Buffer.from("bad")],
  ]) {
    await p
      .locator("#file")
      .setInputFiles({ name, buffer, mimeType: "application/octet-stream" });
    await p.getByText(/elle yapıştırabilir/).waitFor();
    assert.equal(await p.locator("#source").inputValue(), source);
  }
  const route = "**/api/v1/learn/draft";
  await p.route(
    route,
    (r) =>
      r.fulfill({
        status: 422,
        json: { detail: "Taslak doğrulanamadı. Kaynağı kontrol edin." },
      }),
    { times: 1 },
  );
  await draft(p, source);
  await p.getByText(/Taslak doğrulanamadı/).waitFor();
  assert.equal(await p.locator("#source").inputValue(), source);
  assert.equal(await p.locator("#goal").inputValue(), goal);
  let release;
  const gate = new Promise((resolve) => (release = resolve));
  await p.route(
    route,
    async (r) => {
      await gate;
      await r.fulfill({
        status: 503,
        json: { detail: "Model hazır değil. Tekrar dene." },
      });
    },
    { times: 1 },
  );
  await draft(p, source);
  assert(await p.locator("#source").isDisabled());
  assert(await p.getByText(/Model soruları hazırlıyor/).isVisible());
  release();
  await p.getByText(/Model hazır değil/).waitFor();
  assert.equal(await p.locator("#source").inputValue(), source);
  await fixtureDraft(p, source);
  await p.click("#editSource", { trial: true });
  p.once("dialog", (d) => d.accept());
  await p.click("#editSource");
  assert.equal(await p.locator("#source").inputValue(), source);
  assert.equal(await p.locator("#goal").inputValue(), goal);
  console.log(
    "PASS PDF, edited draft body, failure recovery and retry",
  );
}
async function pick(p, text) {
  await p
    .locator("label.pick")
    .filter({ hasText: new RegExp("^" + text + "$") })
    .tap();
  await p.locator("select").selectOption("sure");
}
async function submit(p) {
  await button(p, /Yanıtla/).tap();
}
async function fits(p) {
  assert(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  );
}
async function suite(browser, p) {
  const b = await webkit.launch();
  const tabs = [];
  const errors = [];
  const watch = (tab) => tab.on("pageerror", (e) => errors.push(e.message));
  watch(p);
  try {
    await p.goto(url);
    await pause(2400);
    await p.click("#mode0");
    if (!recording) await attempts(p);
    await pause(2200);
    await fixtureDraft(p, recording ? fixtureSource : await p.locator("#source").inputValue());
    await p.locator('[name="room"]').fill("8-A");
    await pause(3200);
    const changes = {
      initial:
        "100 TL’lik ürün önce %20 zamlanıyor. Ardından yeni fiyat üzerinden %20 indirim yapılıyor. Son fiyat nedir?",
      initialcorrect: "96,00 TL",
      foundation: "Bir sayının %20’si, o sayının beşte biridir.",
      strategy: "İndirim tutarını zamlı fiyat üzerinden hesapla.",
    };
    if (!recording) {
      const approval = p.getByRole("checkbox");
      for (const [key, value] of Object.entries(changes)) {
        await approval.check();
        await p.locator('[name="' + key + '"]').fill(value);
        assert.equal(
          await approval.isChecked(),
          false,
          "Approval stayed active after editing " + key,
        );
        assert(await p.locator('input[name="approved"]:invalid').count());
        await p.getByText(/Taslak değişti/).waitFor();
      }
    }
    for (const name of ["probe", "transfer", "foundation"]) {
      await p
        .locator('[name="' + name + '"]')
        .evaluate((el) => el.scrollIntoView({ block: "center" }));
      await pause(2100);
    }
    const sent = p.waitForRequest((r) => r.url().endsWith("/learn/publish"));
    const code = await publish(p, "8-A");
    const published = (await sent).postDataJSON().lesson;
    if (!recording) {
      assert.equal(published.initial.prompt, changes.initial);
      assert.equal(published.initial.correct, changes.initialcorrect);
      assert.equal(published.foundation, changes.foundation);
      assert.equal(published.strategy, changes.strategy);
    }
    assert.match(code, /^[A-F0-9]{8}$/);
    await shot(p, "code");
    await pause(3500);
    await p.click("#openReport");
    await p.locator("#refresh").waitFor();
    await pause(1600);
    timeline.teacherEnd = Date.now();
    for (const [engine, device, label] of [
      [browser, "Pixel 7", "pixel"],
      [b, "iPhone 13", "iphone"],
    ]) {
      const t = await engine.newPage({
        ...devices[device],
        ...capture(
          device === "Pixel 7" ? 412 : 390,
          device === "Pixel 7" ? 860 : 844,
        ),
      });
      t.setDefaultTimeout(7500);
      tabs.push(t);
      watch(t);
      timeline[label] = Date.now();
      await t.goto(url);
      await t.tap("#mode1");
      if (!recording) {
        await t.setViewportSize({ width: 320, height: 660 });
        await t.fill("#code", "123");
        await button(t, /^Başla →/).tap();
        await t.getByText(/8 karakter gir/).waitFor();
        await t.fill("#code", code === "FFFFFFFF" ? "00000000" : "FFFFFFFF");
        await button(t, /^Başla →/).tap();
        await t.getByText(/Sınıf bulunamadı/).waitFor();
        await fits(t);
        await t.setViewportSize(devices[device].viewport);
      }
    }
    const both = (fn) => Promise.all(tabs.map(fn));
    timeline.students = Date.now();
    await pause(1700);
    await both((t) => t.fill("#code", code));
    await pause(2200);
    await both((t) => button(t, /^Başla →/).tap());
    await both((t) => t.locator("#answerForm").waitFor());
    await both(fits);
    await pause(3500);
    if (!recording) {
      const t = tabs[0];
      await t.locator(".pick").filter({ hasText: "100 TL" }).tap();
      await submit(t);
      assert(await t.locator("select:invalid").count());
      await pick(t, "100 TL");
      await t.route("**/learn/answer", (r) => r.abort(), { times: 1 });
      await submit(t);
      await t.getByText(/Seçimlerin korunuyor/).waitFor();
      assert.equal(await t.locator("select").inputValue(), "sure");
      assert.equal(await t.locator("input:checked").count(), 1);
    }
    await both((t) => pick(t, "100 TL"));
    await pause(2100);
    await both(submit);
    await both((t) => t.getByText("Sade soru", { exact: true }).waitFor());
    await pause(2700);
    await both((t, i) => pick(t, i === 0 ? (recording ? "96 TL" : changes.initialcorrect) : "80 TL"));
    await both(submit);
    await tabs[0].locator(".support.reading").waitFor();
    assert(
      !(await tabs[0].locator(".notice").innerText()).includes("undefined"),
    );
    await tabs[1].getByText("Ön bilgi kontrolü").waitFor();
    await pick(tabs[1], "15 TL");
    await pause(2600);
    await submit(tabs[1]);
    await tabs[1].locator(".support.foundation").waitFor();
    await both(fits);
    await both((t, i) => shot(t, "support" + i));
    await pause(6600);
    await both((t) =>
      t
        .locator("#answerForm")
        .evaluate((el) => el.scrollIntoView({ block: "end" })),
    );
    await pause(3300);
    await both((t) => pick(t, "198 TL"));
    await pause(1800);
    await submit(tabs[0]);
    await tabs[0].locator("#again").waitFor();
    await p.click("#refresh");
    await p.getByText("1 / 1", { exact: true }).waitFor();
    await pause(1000);
    await submit(tabs[1]);
    await tabs[1].locator("#again").waitFor();
    await pause(3600);
    timeline.studentsEnd = Date.now();
    await pause(1400);
    await p.click("#refresh");
    await p.getByText("2 / 2", { exact: true }).waitFor();
    assert.deepEqual(await p.locator(".metric strong").allTextContents(), [
      "2",
      "2",
      "2 / 2",
    ]);
    assert.equal(await p.locator("#reading").innerText(), "1");
    assert.equal(
      await p.locator(".wrongReport li").first().locator("b").innerText(),
      "2",
    );
    assert.equal(await p.locator("#foundation").innerText(), "1");
    await shot(p, "report");
    await pause(6000);
    timeline.end = Date.now();
    if (recording) {
      timeline.files = [p, ...tabs].map((t) => t.video().path());
      timeline.files = await Promise.all(timeline.files);
      require("node:fs").writeFileSync(
        path.join(recording, "timeline.json"),
        JSON.stringify(timeline, null, 2),
      );
    }
    p.once("dialog", (d) => d.accept());
    await p.click("#close");
    await p.locator("#mode0").waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "PASS 8-A, Pixel + iPhone, two distinct routes, interim report and 2/2 final",
    );
  } finally {
    for (const t of tabs) await t.close();
    await b.close();
  }
}
// Exercise both draft contracts without depending on model availability.
// Publishing, answers, session counts and class deletion use the real API.
async function contracts(browser, width) {
  const context = await browser.newContext({
    viewport: { width, height: 820 },
    hasTouch: true,
  });
  const p = await context.newPage();
  p.setDefaultTimeout(7500);
  try {
    await context.addInitScript(() => {
      Object.defineProperty(window, "SpeechSynthesisUtterance", {
        value: class {
          constructor(text) {
            this.text = text;
          }
        },
      });
      Object.defineProperty(window, "speechSynthesis", {
        value: {
          cancel() {
            window.pendingSpeech = null;
          },
          speak(utterance) {
            if (utterance.lang !== "tr-TR" || !utterance.text.includes("TL"))
              throw Error("Unexpected speech");
            if (window.voice === "start") {
              utterance.onstart();
              utterance.onend();
            } else if (window.voice === "error") utterance.onerror();
            else window.pendingSpeech = utterance;
          },
        },
      });
    });
    const lesson = exampleLesson;
    const legacy = structuredClone(lesson);
    for (const key of ["reading", "plain", "misconceptions"])
      delete legacy[key];
    for (const key of ["initial", "probe", "transfer"])
      delete legacy[key].wrong_tags;
    for (const value of [legacy, lesson]) {
      await p.goto(url);
      await p.click("#mode0");
      await p.fill("#source", pages.join(" "));
      await p.fill("#goal", goal);
      await p.route("**/learn/draft", (r) => r.fulfill({ json: value }), {
        times: 1,
      });
      await draft(p, pages.join(" "));
      await p.locator("[name=initial]").waitFor();
      assert.equal(await p.locator("fieldset").count(), value.plain ? 4 : 3);
      if (value.plain) {
        const prompt = p.locator("[name=initial]");
        const warning = p.locator("fieldset .reportWarning").first();
        await prompt.fill(
          lesson.initial.prompt +
            " (100 TL, 80 TL) Bu paragrafın ana düşüncesi nedir?",
        );
        await warning.waitFor();
        assert.match(await warning.innerText(), /birden fazla soru/);
        assert.match(await warning.innerText(), /Seçenekler/);
        await prompt.fill(lesson.initial.prompt);
        await warning.waitFor({ state: "hidden" });
        await p.fill("[name=tagName0]", "İki oranı birbirine eşitleme");
        await p.fill("[name=reading]", lesson.reading + " Tekrar oku.");
        await p.fill("[name=initial1]", "81 TL");
        assert.equal(await p.inputValue("[name=initialTag1]"), "");
        await p.fill("[name=initial1]", lesson.initial.wrong[1]);
        await p.selectOption("[name=initialTag1]", "Y3");
        assert(await p.locator("[name=plainTag1]").isDisabled());
        await p.fill("[name=plain]", lesson.plain.prompt.replace("Son fiyat kaç TL?", "Ne kadar ödenir?"));
      }
      await fits(p);
      await shot(p, "approval-" + width);
      if (value.plain) {
        await p.route(
          "**/learn/publish",
          (r) =>
            r.fulfill({
              status: 422,
              json: {
                detail:
                  "Yüzde hesabını ve seçenekleri kontrol edip yeniden deneyin.",
              },
            }),
          { times: 1 },
        );
        await p.fill("[name=room]", "Deneme");
        await p.getByRole("checkbox").check();
        await button(p, /Onayla/).click();
        await p.getByText(/40 TL gibi tutarlar/).waitFor();
        assert.equal(await p.inputValue("[name=plainTag1]"), "Y3");
        assert.equal(
          await p.inputValue("[name=reading]"),
          lesson.reading + " Tekrar oku.",
        );
      }
      const sent = p.waitForRequest("**/learn/publish");
      const code = await publish(p, "Deneme");
      const edited = (await sent).postDataJSON().lesson;
      if (!value.plain) {
        assert.deepEqual(edited, legacy);
        await p.click("#openReport");
        await p.locator("#close").waitFor();
        assert.equal(await p.locator(".listenCount,.wrongReport").count(), 0);
      } else {
        assert.deepEqual(edited.plain.wrong, lesson.plain.wrong);
        assert.deepEqual(edited.plain.wrong_tags, ["Y1", "Y3"]);
        assert.equal(edited.plain.prompt, lesson.plain.prompt.replace("Son fiyat kaç TL?", "Ne kadar ödenir?"));
        assert.equal(edited.reading, lesson.reading + " Tekrar oku.");
        assert.equal(
          edited.misconceptions.Y1.ad,
          "İki oranı birbirine eşitleme",
        );
        assert.equal(
          edited.misconceptions.Y1.note,
          lesson.misconceptions.Y1.note,
        );
        await p.click("#openReport");
        await p.locator("#refresh").waitFor();
        const t = await p.context().newPage();
        t.setDefaultTimeout(7500);
        for (const mode of ["error", "cancel", "start"]) {
          await t.goto(url);
          await t.click("#mode1");
          await t.fill("#code", code);
          await button(t, /^Başla →/).click();
          await t.evaluate((v) => (window.voice = v), mode);
          await t.click("#listen");
          if (mode === "start") await t.click("#listen");
          await fits(t);
          await shot(t, "listen-" + width);
          for (const [i, answer] of [
            "100 TL",
            ...(mode === "start"
              ? [lesson.plain.correct]
              : [lesson.plain.wrong[0], mode === "error" ? "30 TL" : "15 TL"]),
            "198 TL",
          ].entries()) {
            await pick(t, answer);
            const reply = t.waitForRequest("**/learn/answer");
            await submit(t);
            assert.equal(
              (await reply).postDataJSON().listened,
              mode === "start" && i === 0,
            );
          }
          await t.locator("#again").waitFor();
          const refresh = p.waitForResponse("**/learn/rooms/*");
          await p.click("#refresh");
          const data = await (await refresh).json();
          assert.equal(data.listened, mode === "start" ? 1 : 0);
          await p
            .getByText(data.completed + " / " + data.completed, { exact: true })
            .waitFor();
        }
        await t.close();
        assert.equal(await p.locator("#strategy").innerText(), "1");
        assert.equal(await p.locator("#reading").innerText(), "1");
        assert.equal(
          await p.locator(".metric strong").first().innerText(),
          "3",
        );
        assert.equal(await p.locator("#foundation").innerText(), "1");
        assert.equal(await p.locator(".listenCount strong").innerText(), "1");
        await fits(p);
        await shot(p, "sessions-" + width);
        await p.route(
          "**/learn/rooms/*",
          async (r) => {
            const data = await (await r.fetch()).json();
            delete data.wrong_choices_by_step;
            await r.fulfill({ json: data });
          },
          { times: 1 },
        );
        const refresh = p.waitForResponse("**/learn/rooms/*");
        await p.click("#refresh");
        await refresh;
        await p
          .getByText("İlk sorudaki etiketli yanlışlar", { exact: true })
          .waitFor();
      }
      p.once("dialog", (d) => d.accept());
      await p.click("#close");
      await p.locator("#mode0").waitFor();
    }
    console.log(
      "PASS",
      width,
      "legacy and expanded draft fixtures, repeat sessions, speech error/cancel/start, legacy report and delete",
    );
  } finally {
    await context.close();
  }
}
// Exercise a deterministic draft and real classroom reporting/answer requests.
async function stepReport(browser, width) {
  const context = await browser.newContext({
    viewport: { width, height: 820 },
    hasTouch: true,
  });
  context.setDefaultTimeout(8500);
  const teacher = await context.newPage();
  const reports = "**/learn/rooms/*";
  const sections = teacher.locator(".wrongReport");
  const titles = [
    "İlk soru",
    "Sadeleştirilmiş soru",
    "Tanılayıcı soru",
    "Pekiştirme sorusu",
  ];
  try {
    await teacher.goto(url);
    await teacher.click("#mode0");
    await fixtureDraft(teacher);
    const plainWrong = await teacher.inputValue("[name=plain0]");
    const code = await publish(teacher, "Aşama testi");
    const first = teacher.waitForResponse(reports);
    await teacher.click("#openReport");
    const initial = await (await first).json();
    await teacher.locator("#refresh").waitFor();
    if (initial.wrong_choices_by_step == null) {
      assert(
        !process.env.PAYDA_REQUIRE_STEPS,
        "Server did not provide wrong_choices_by_step",
      );
      await teacher
        .getByText("İlk sorudaki etiketli yanlışlar", { exact: true })
        .waitFor();
      console.log("SKIP", width, "step breakdown unavailable on legacy server");
      return;
    }
    assert.deepEqual(await sections.locator("h3").allTextContents(), titles);
    assert.equal(await sections.locator("p").count(), 4);
    for (const done of [false, true]) {
      const t = await context.newPage();
      await t.goto(url);
      await t.click("#mode1");
      await t.fill("#code", code);
      await button(t, /^Başla →/).click();
      for (const answer of done
        ? ["100 TL", plainWrong, "20 TL", "200 TL"]
        : ["100 TL"]) {
        await pick(t, answer);
        await submit(t);
      }
      if (done) await t.locator("#again").waitFor();
      else await t.getByText("Sade soru", { exact: true }).waitFor();
      await t.close();
      const response = teacher.waitForResponse(reports);
      await teacher.click("#refresh");
      const stats = await (await response).json();
      const expected = done ? [2, 1, 1, 1] : [1, 0, 0, 0];
      assert.deepEqual(
        [stats.started, stats.completed],
        done ? [2, 1] : [1, 0],
      );
      const byStep = stats.wrong_choices_by_step;
      assert.deepEqual(stats.wrong_choices, byStep.initial);
      await teacher
        .locator(".metric strong")
        .filter({ hasText: new RegExp("^" + stats.started + "$") })
        .first()
        .waitFor();
      assert.deepEqual(await sections.locator("h3").allTextContents(), titles);
      for (const [i, key] of [
        "initial",
        "plain",
        "probe",
        "transfer",
      ].entries()) {
        const entries = byStep[key] ?? [];
        const section = sections.nth(i);
        if (!expected[i]) {
          assert.deepEqual(entries, []);
          assert.equal(
            await section.locator("p").innerText(),
            "Bu aşamada etiketli yanlış yok.",
          );
          continue;
        }
        assert.equal(entries.length, 1);
        const [{ id, ad, count }] = entries;
        assert.equal(count, expected[i]);
        assert.equal(id, key === "probe" ? "Y2" : "Y1");
        assert.deepEqual(
          await section.locator("li span,li div,li b").allTextContents(),
          [id, stats.selected_options[key][id] + " · " + ad, String(count)],
        );
      }
      await fits(teacher);
      await shot(teacher, (done ? "steps-real-" : "steps-partial-") + width);
    }
    console.log(
      "PASS",
      width,
      "real API, empty steps, incomplete session, step totals 2/1/1/1",
    );
  } finally {
    if (await teacher.locator("#close").count()) {
      teacher.once("dialog", (d) => d.accept());
      await teacher.click("#close");
      await teacher.locator("#mode0").waitFor();
    }
    await context.close();
  }
}
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  const p = await browser.newPage({ ...capture(1280, 850) });
  timeline.teacher = Date.now();
  p.setDefaultTimeout(9000);
  try {
    if (process.env.PAYDA_LIVE === "extended") await liveExtended(p);
    else if (process.env.PAYDA_LIVE) await live(p);
    else {
      await suite(browser, p);
      if (!recording)
        for (const width of [360, 1280]) {
          await contracts(browser, width);
          await stepReport(browser, width);
        }
    }
  } catch (e) {
    console.error((await p.locator("body").innerText()).slice(-500));
    throw e;
  } finally {
    await p.close();
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
