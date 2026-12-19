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
    });
};
const button = (p, name) => p.getByRole("button", { name });
const goal = "Ardışık yüzde değişimlerinde yeni tutarı hesaplama";
const pages = ["Yüzde ve fiyat", "200 TL üzerinden %20 zam ve %10 indirim."];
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
async function live(p) {
  await p.goto(url);
  await p.click("#mode0");
  const text = await pdf(p);
  await shot(p, "pdf");
  const start = Date.now();
  const result = p.waitForResponse((r) => r.url().endsWith("/learn/draft"), {
    timeout: 135000,
  });
  await draft(p, text);
  const response = await result;
  const lesson = await response.json();
  console.log(response.status(), Date.now() - start, JSON.stringify(lesson));
  if (!response.ok) {
    assert.equal(await p.locator("#source").inputValue(), text);
    throw Error("Live generation failed");
  }
  await p.locator('[name="initial"]').waitFor();
  await shot(p, "live");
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
  await p.click("#example");
  await p.click("#editSource", { trial: true });
  p.once("dialog", (d) => d.accept());
  await p.click("#editSource");
  assert.equal(await p.locator("#source").inputValue(), source);
  assert.equal(await p.locator("#goal").inputValue(), goal);
  console.log(
    "PASS PDF, edited draft body, failure recovery and manual fallback",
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
    await p.click("#example");
    await p.locator('[name="initial"]').waitFor();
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
    await both((t, i) => pick(t, i === 0 ? "45 TL" : "30 TL"));
    await both(submit);
    await tabs[0].locator(".support.reading").waitFor();
    assert(!((await tabs[0].locator(".notice").innerText()).includes("undefined")));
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
    assert.equal(await p.locator(".wrongReport li").first().locator("b").innerText(), "2");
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
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  const p = await browser.newPage({ ...capture(1280, 850) });
  timeline.teacher = Date.now();
  p.setDefaultTimeout(9000);
  try {
    if (process.env.PAYDA_LIVE) await live(p);
    else await suite(browser, p);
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
