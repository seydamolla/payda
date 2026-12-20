// Exercise the exported home against a local FastAPI instance. No model needed.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const origin = process.env.PAYDA_BASE_URL || "http://127.0.0.1:8231/";
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const p = await browser.newPage();
    p.setDefaultTimeout(15000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    const button = (name) => p.getByRole("button", { name });
    async function home() {
      await p.goto(origin);
      await p.locator(".courses .orbitSlot button").first().waitFor();
    }
    await home();
    const data = await (
      await p.request.get(new URL("/api/v1/learn/topics", origin).href)
    ).json();
    assert.equal(
      await p.locator(".courses .orbitSlot button").count(),
      data.subjects.length,
    );
    for (const width of [320, 390, 680, 720, 860, 1024, 1440]) {
      await p.setViewportSize({ width, height: 800 });
      await button(/Matematik/).click();
      await p.getByRole("dialog").waitFor();
      assert.deepEqual(
        await p.evaluate(() =>
          Array.from(
            document.querySelectorAll(
              ".topbar,.starts,.courses,.resources,dialog,.filters",
            ),
          )
            .filter((el) => el.scrollWidth > el.clientWidth + 1)
            .map((el) => el.className),
        ),
        [],
        String(width),
      );
      await p.keyboard.press("Escape");
    }
    await p.evaluate(() =>
      sessionStorage.setItem("payda:teacher-generation", "pending"),
    );
    for (const grade of [1, 7, 12]) {
      await button(/Matematik/).click();
      await p.getByLabel("Sınıf", { exact: true }).selectOption(String(grade));
      const topic = data.subjects
        .find((c) => c.subject === "Matematik")
        .topics.find((t) => t.grades.includes(grade));
      await p.getByPlaceholder("Konu ara").fill(topic.topic);
      await p.locator(".catalog a").first().click();
      await p.waitForFunction(
        (g) => document.querySelector("#gradeSelect")?.value === String(g),
        grade,
      );
      assert.equal(await p.inputValue("#goal"), topic.goal);
      assert.equal(await p.inputValue("#topicSelect"), topic.topic);
      const notes = "Ders notu denemesi. Bu metin yeniden denerken kaybolmamalı.";
      await p.fill("#source", notes);
      if (grade === 7) {
        for (const status of [422, 503]) {
          await p.route("**/learn/solo", (route) => route.fulfill({
            status,
            json: { status, detail: "Kaynağı kontrol edip yeniden deneyin." },
          }), { times: 1 });
          const response = p.waitForResponse("**/learn/solo");
          await p.click("#createLesson");
          const result = await response;
          assert.equal(result.status(), status);
          assert.deepEqual(result.request().postDataJSON(), {
            source_mode: "topic",
            subject: "Matematik",
            topic: topic.topic,
            grade_level: "7",
            goal: topic.goal,
            source: notes,
          });
          await button("Yeniden dene").waitFor();
          await p.getByText(/Sorular hazır değil/).waitFor();
          assert.equal(await p.inputValue("#source"), notes);
          assert.equal(await p.inputValue("#topicSelect"), topic.topic);
          assert.equal(await p.inputValue("#goal"), topic.goal);
        }
      }
      await p.click("#back");
      await p.locator(".courses").waitFor();
      assert.equal(
        await p.evaluate(() =>
          sessionStorage.getItem("payda:teacher-generation"),
        ),
        "pending",
      );
    }
    await p.evaluate(() =>
      sessionStorage.removeItem("payda:teacher-generation"),
    );
    for (const [link, mode] of [
      ["Dosya yükle", "Pdf"],
      ["Fotoğraf çek", "Camera"],
      ["Metin gir", "Text"],
    ]) {
      await p.getByRole("link", { name: new RegExp(link) }).click();
      assert.equal(
        await p.getAttribute("#mode" + mode, "aria-pressed"),
        "true",
      );
      await home();
    }
    await button("Görevlerim").click();
    await p.getByRole("dialog").getByRole("link", {name:"Sınıfa katıl"}).click();
    await p.fill("#code", "12ab");
    await p.locator("form button").click();
    assert.match(await p.innerText("#status"), /8 karakter/);
    await home();
    await p.getByRole("link", { name: /Öğretmen alanı/ }).click();
    await p.getByText("Yerel servis hazır").waitFor();
    await p.getByRole("link", { name: "Etkinlik hazırla" }).click();
    await p.locator("#createLesson").waitFor();
    await p.route("**/learn/topics", (r) => r.abort(), { times: 1 });
    await p.goto(origin);
    await button("Tekrar dene").click();
    await p.locator(".courses .orbitSlot button").first().waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "PASS student home: catalog, filters, handoff, teacher draft isolation, join validation, 422/503 retry, 320–1440 px",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
