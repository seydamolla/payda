// Exercise the real workshop script with an isolated HTML fixture server and
// model/API responses intercepted at the browser boundary.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");

const lesson = structuredClone(require("../examples/percentage_misconceptions.json").lesson);
lesson.generation_method = "llm";
lesson.source_id = "test-source";
lesson.initial.source_refs = [{ block_id: "B1", excerpt: "100 TL" }];
lesson.initial.concept_id = "C1";
lesson.misconceptions.Y1.hint = "İkinci oran hangi tutara uygulanır?";
lesson.misconceptions.Y1.follow_up = "İlk işlemden sonraki tutarı yaz.";
const body = { source: "100 TL önce %20 artar, sonra %20 azalır.", goal: "Ardışık yüzde değişimleri" };
const origin = "http://localhost:18299";
const base = origin + "/atolye/";
const api = origin + "/api/v1/learn/";
const initial = { id: "attempt", step: "initial", skill: lesson.skill, question: {
  prompt: lesson.initial.prompt, options: [lesson.initial.correct, ...lesson.initial.wrong],
}};

async function main() {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(5000);
    page.on("pageerror", (error) => console.error(error));
    const calls = [];
    await page.route(base + "**", (route) => {
      const file = new URL(route.request().url()).pathname.split("/").at(-1) || "index.html";
      const types = {
        "index.html": "text/html",
        "app.js": "application/javascript",
        "generation.js": "application/javascript",
        "review.js": "application/javascript",
        "style.css": "text/css",
      };
      return route.fulfill({ contentType: types[file] + "; charset=UTF-8", body: readFileSync(path.join(__dirname, "../frontend/public/atolye", file)) });
    });
    await page.route(api + "**", (route) => {
      const request = route.request();
      const action = request.url().slice(api.length);
      const data = request.postDataJSON();
      calls.push({ action, method: request.method(), data });
      if (action === "draft") return route.fulfill({ json: lesson });
      if (action === "publish") return route.fulfill({ json: { code: "ABCDEF12", key: "owner" } });
      if (action === "solo") return route.fulfill({ json: initial });
      if (action === "answer") return route.fulfill({ json: {
        ...initial, step: "transfer", question: { prompt: lesson.transfer.prompt, options: [lesson.transfer.correct, ...lesson.transfer.wrong] },
        feedback: { correct: false, note: "İşlemi tekrar incele.", route: "strategy", support: lesson.strategy, hint: lesson.misconceptions.Y1.hint },
      } });
      return route.fulfill({ status: 404, json: { detail: "Unknown request" } });
    });
    for (const [mode, action] of [[0, "draft"], [2, "solo"]]) {
      await page.goto(base);
      await page.click("#mode" + mode);
      assert.equal(await page.getByRole("button", { name: /hazır.*örne/i }).count(), 0);
      const generate = page.getByRole("button", { name: "Yapay zekâ ile hazırla" });
      const count = calls.length;
      await generate.click();
      assert.equal(await page.locator("#goal").evaluate((el) => el.validity.valid), false);
      assert.equal(calls.length, count);
      await page.fill("#source", body.source);
      await page.fill("#goal", body.goal);
      await generate.click();
      if (action === "draft") {
        await page.locator("[name=initial]").waitFor();
        assert.equal(await page.getByLabel(/Y1.*İpucu/).inputValue(), lesson.misconceptions.Y1.hint);
        await page.fill("[name=room]", "8-A");
        await page.getByRole("checkbox").check();
        await page.getByRole("button", { name: /Onayla/ }).click();
        await page.locator("#openReport").waitFor();
        const published = calls.at(-1).data.lesson;
        assert.equal(published.generation_method, "llm");
        assert.equal(published.source_id, "test-source");
        assert.deepEqual(published.initial.source_refs, lesson.initial.source_refs);
        assert.equal(published.initial.concept_id, "C1");
        assert.equal(published.misconceptions.Y1.hint, lesson.misconceptions.Y1.hint);
        assert.equal(published.misconceptions.Y1.follow_up, lesson.misconceptions.Y1.follow_up);
      } else {
        await page.locator("#answerForm").waitFor();
        await page.getByText("100 TL", { exact: true }).click();
        await page.locator("select").selectOption("sure");
        await page.getByRole("button", { name: /Yanıtla/ }).click();
        await page.getByText(lesson.misconceptions.Y1.hint, { exact: false }).waitFor();
      }
      if (action === "draft") {
        assert.deepEqual(calls[count], { action: "generations", method: "POST", data: body });
        assert.deepEqual(calls[count + 1], { action, method: "POST", data: body });
      } else {
        assert.deepEqual(calls[count], { action, method: "POST", data: body });
      }
    }
    assert.deepEqual(calls.map((call) => call.action), ["generations", "draft", "publish", "solo", "answer"]);
    console.log("PASS teacher and individual source generation, metadata, adaptive hint");
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
