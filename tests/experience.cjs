// The workshop generation and extended report APIs are not present on older servers.
// Intercept only their wire contracts and exercise the actual form and navigation.
const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const url = process.env.PAYDA_WORKSHOP || "http://127.0.0.1:8231/atolye/";
const source = "Kitabın fiyatı 240 TL. Önce zam sonra indirim uygulanır.";
const lesson = structuredClone(
  require("../examples/percentage_misconceptions.json").lesson,
);
const steps = ["initial", "plain", "probe", "transfer"];
for (const key of steps)
  Object.assign(lesson[key], {
    concept_id: "C1",
    generation_method: "hybrid",
    source_refs: [{ block_id: "B2", excerpt: "Kitabın fiyatı 240 TL." }],
  });
Object.assign(lesson.misconceptions.Y1, {
  hint: "İlk fiyata bak.",
  follow_up: "Zam sonrası fiyat ne oldu?",
});
const report = {
  name: "6-A",
  skill: lesson.skill,
  completed: 28,
  started: 30,
  initial: 12,
  transfer: 22,
  confident_errors: 7,
  listened: 8,
  routes: { strategy: 7, reading: 5, direct: 10, foundation: 6 },
  outcomes: {
    wrong_to_correct: 12,
    wrong_to_wrong: 4,
    correct_to_correct: 10,
    correct_to_wrong: 2,
  },
  recovery: { eligible: 16, successful: 12, rate: 0.75 },
  transfer_by_route: { strategy: { eligible: 7, successful: 6, rate: 6 / 7 } },
  wrong_choices_by_step: Object.fromEntries(
    steps.map((k) => [k, [{ id: "Y1", ad: "İlk tutar", count: 2 }]]),
  ),
};
async function run(engine, width) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  const p = await browser.newPage({ viewport: { width, height: 830 } });
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.setDefaultTimeout(7500);
  async function shot(name) {
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
      "horizontal scroll: " + name,
    );
    if (process.env.PAYDA_SHOTS)
      await p.screenshot({
        path: path.join(process.env.PAYDA_SHOTS, name + "-" + width + ".png"),
        fullPage: true,
      });
  }
  try {
    let owner, operation;
    function verifyOwner(r) {
      assert.equal(r.request().headers()["x-generation-key"], owner);
      assert(!r.request().url().includes(owner));
    }
    let posts = 0,
      stopped = 0,
      job = { status: "RUNNING", stage: "SOURCE_ANALYSIS", progress: 10 },
      published;
    await p.route("**/learn/generations", (r) => {
      posts++;
      const h = r.request().headers();
      assert(h["x-generation-key"]?.length >= 32 && h["idempotency-key"]);
      if (posts === 2) {
        verifyOwner(r);
        assert.equal(operation, h["idempotency-key"]);
      } else assert.notEqual(operation, h["idempotency-key"]);
      owner = h["x-generation-key"];
      operation = h["idempotency-key"];
      if (posts === 1) return r.abort();
      assert.equal(r.request().postDataJSON().source, source);
      return r.fulfill({
        status: 202,
        json: { job_id: "test-1", status: "QUEUED" },
      });
    });
    await p.route("**/learn/generations/test-1/sources", (r) => {
      verifyOwner(r);
      return r.fulfill({
        json: { blocks: [{ block_id: "B2", text: source }], by_step: {} },
      });
    });
    await p.route("**/learn/generations/test-1", (r) => {
      verifyOwner(r);
      if (r.request().method() === "DELETE") {
        stopped++;
        return r.fulfill({ status: 204 });
      }
      return job ? r.fulfill({ json: job }) : r.abort();
    });
    await p.goto(url);
    await p.click("#mode0");
    await p.fill("#goal", "Yüzdeleri karşılaştır");
    await p.fill("#source", "a".repeat(4499) + "🌿");
    assert(await p.locator("#source").evaluate((el) => el.validity.valid));
    await p.fill("#source", "x".repeat(4501));
    assert(await p.isVisible("#lengthIssue"));
    assert(await p.locator("#source").evaluate((el) => el.validity.valid));
    await p.fill("#source", "x".repeat(60000));
    assert(await p.locator("#source").evaluate((el) => el.validity.valid));
    await p.fill("#source", "x".repeat(60001));
    assert(!(await p.locator("#source").evaluate((el) => el.validity.valid)));
    await p.click("#createLesson");
    assert.equal(posts, 0);
    await p.fill("#source", "");
    await p.route("**/documents/extract", (r) =>
      r.fulfill({ json: { pages: [{ number: 2, text: source }] } }),
    );
    await p.setInputFiles("#file", {
      name: "test.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("fixture"),
    });
    await p.getByText(/sayfa aktarıldı/).waitFor();
    await p.click("#createLesson");
    await p.getByText(/Sunucuya ulaşılamadı/).waitFor();
    await p.reload();
    assert.equal(await p.inputValue("#source"), source);
    await p.click("#createLesson");
    await p.locator("#jobStage").waitFor();
    await p.reload();
    await p
      .locator("#jobStage")
      .filter({ hasText: "Kaynak inceleniyor" })
      .waitFor();
    assert.equal(posts, 2);
    await shot("progress");
    job = null;
    await p.locator("#checkJob").waitFor();
    job = { status: "QUESTION_GENERATION" };
    await p.click("#checkJob");
    await p
      .locator("#jobStage")
      .filter({ hasText: "Sorular hazırlanıyor" })
      .waitFor();
    await p.click("#cancelJob");
    await p.locator("#source").waitFor();
    assert.equal(stopped, 1);
    assert.equal(await p.inputValue("#source"), source);
    job = { status: "FAILED", stage: "VALIDATION", error: "İlgisiz kaynak" };
    await p.click("#createLesson");
    await p.getByText("İlgisiz kaynak").waitFor();
    assert.equal(await p.inputValue("#source"), source);
    await p.reload();
    assert.equal(await p.inputValue("#source"), source);
    job = { status: "SUCCEEDED", result: { lesson: {} } };
    await p.click("#createLesson");
    await p.getByText(/Taslak eksik/).waitFor();
    assert.equal(await p.inputValue("#source"), source);
    const invalid = structuredClone(lesson);
    invalid.probe.source_refs[0].excerpt = "Bu alıntı ders notunda yok.";
    job = { status: "SUCCEEDED", result: { lesson: invalid } };
    await p.click("#createLesson");
    await p.locator("[name=probeSource][aria-invalid=true]").waitFor();
    assert.match(
      await p.innerText("#reviewFindings"),
      /Kaynak kanıtı doğrulanamadı/,
    );
    await p.selectOption("[name=probeSource]", "0");
    assert.equal(
      await p.getAttribute("[name=probeSource]", "aria-invalid"),
      null,
    );
    p.once("dialog", (dialog) => dialog.accept());
    await p.click("#editSource");
    job = {
      status: "SUCCEEDED",
      result: {
        lesson,
        findings: [
          {
            severity: "blocking",
            field: "probe.correct",
            code: "irrelevant_source",
          },
        ],
      },
    };
    await p.click("#createLesson");
    await p.locator("[name=tagHint0]").waitFor();
    assert.equal(await p.locator(".evidence").count(), 4);
    assert.match(
      await p.locator(".evidence").first().innerText(),
      /Sayfa 2 · B2/,
    );
    assert.match(
      await p.locator(".origin").first().innerText(),
      /Hesaplama ve dil modeli/,
    );
    await p.fill("[name=room]", "6-A");
    const check = p.locator("[name=approved]");
    const publish = p.getByText("Onayla ve sınıf kodu oluştur");
    await check.check();
    await publish.click();
    assert.equal(
      await p.locator("[name=probecorrect]").getAttribute("aria-invalid"),
      "true",
    );
    await p.fill("[name=probecorrect]", "123 TL");
    assert(!(await check.isChecked()));
    await p.fill("[name=transfer]", lesson.initial.prompt);
    assert.match(await p.innerText("#reviewFindings"), /benzer/);
    await p.fill("[name=transfer]", lesson.transfer.prompt);
    for (const [field, value] of [
      ["tagHint0", "Yüzdeyi hangi tutara uyguladın?"],
      ["follow_up0", "Tutar değişti mi?"],
      ["tagNote0", "Öğretmene özel"],
    ]) {
      await check.check();
      await p.fill("[name=" + field + "]", value);
      assert(!(await check.isChecked()));
    }
    await p.selectOption("[name=transferSource]", "0");
    await shot("evidence");
    await p.route(
      "**/learn/publish",
      (r) =>
        r.fulfill({
          status: 422,
          json: {
            detail:
              "transfer — Y1 için ipucu yanıtı açıklıyor. İpucunu değiştirin veya kaldırın.",
          },
        }),
      { times: 1 },
    );
    await check.check();
    await publish.click();
    await p.locator("[name=tagHint0][aria-invalid=true]").waitFor();
    assert(!(await check.isChecked()));
    await p.fill("[name=tagHint0]", "İkinci işlemi tekrar düşün.");
    assert.equal(await p.getAttribute("[name=tagHint0]", "aria-invalid"), null);
    await p.route(
      "**/learn/publish",
      (r) =>
        r.fulfill({
          status: 422,
          json: {
            detail: [
              {
                loc: ["body", "lesson", "misconceptions", "Y1", "hint"],
                msg: "İpucunu kontrol et.",
              },
            ],
          },
        }),
      { times: 1 },
    );
    await check.check();
    await publish.click();
    await p.locator("[name=tagHint0][aria-invalid=true]").waitFor();
    assert(!(await check.isChecked()));
    await p.fill("[name=tagHint0]", "Yüzdeyi hangi tutara uyguluyorsun?");
    await p.route("**/learn/publish", (r) => {
      verifyOwner(r);
      assert.equal(r.request().postDataJSON().generation_id, "test-1");
      published = r.request().postDataJSON().lesson;
      assert.equal(published.transfer.source_refs[0].excerpt, source);
      return r.fulfill({ json: { code: "1234ABCD", key: "test" } });
    });
    await p.route("**/learn/rooms/1234ABCD?include_insights=true", (r) =>
      r.fulfill({ json: report }),
    );
    await check.check();
    await publish.click();
    await p.click("#openReport");
    assert.deepEqual(published.initial.source_refs, lesson.initial.source_refs);
    assert.equal(published.misconceptions.Y1.follow_up, "Tutar değişti mi?");
    assert.equal(published.misconceptions.Y1.note, "Öğretmene özel");
    const stats = await p.innerText(".results");
    for (const s of [
      "%75",
      "%42,9",
      "%78,6",
      "%85,7",
      "İlk tutar · 8",
      "Yanlıştan doğruya",
      "Doğrudan yanlışa",
    ])
      assert(stats.includes(s), s);
    await shot("outcomes");
    await p.route(
      "**/learn/rooms/1234ABCD?include_insights=true",
      (r) =>
        r.fulfill({
          json: {
            ...report,
            completed: 0,
            initial: 0,
            transfer: 0,
            routes: {},
            outcomes: null,
            transfer_by_route: null,
            recovery: { eligible: 0, successful: 0, rate: null },
            wrong_choices_by_step: {},
          },
        }),
      { times: 1 },
    );
    await p.click("#refresh");
    await p.getByText("Uygun oturum yok").waitFor();
    assert(!/NaN|%0|Infinity/.test(await p.innerText(".results")));
    await p.goto(url);
    await p.click("#mode1");
    await p.route("**/learn/rooms/1234ABCD/join", (r) =>
      r.fulfill({
        json: {
          step: "transfer",
          skill: lesson.skill,
          question: { prompt: "Son fiyat?", options: ["A", "B", "C"] },
          feedback: {
            correct: false,
            note: "Tekrar dene",
            hint: published.misconceptions.Y1.hint,
          },
        },
      }),
    );
    await p.fill("#code", "1234ABCD");
    await p.click("form button");
    assert.match(await p.innerText(".personalHint"), /Yüzdeyi hangi tutara/);
    assert(!(await p.innerText("body")).includes("Öğretmene özel"));
    assert.deepEqual(errors, []);
    console.log(
      "PASS",
      engine.name(),
      width,
      "limits, progress, resume, offline, cancel, retry, malformed draft, evidence, approval, report, hint",
    );
  } catch (e) {
    console.error(errors, (await p.innerText("body")).slice(-350));
    throw e;
  } finally {
    await browser.close();
  }
}
(async () => {
  await run(chromium, 1280);
  await run(webkit, 360);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
