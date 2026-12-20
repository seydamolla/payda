// Presentation only. Exercise the exported UI without submitting any student work.
const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict");
const base = process.env.PAYDA_BASE_URL || "http://127.0.0.1:8231/";
(async () => {
  const browser = await (process.env.PAYDA_WEBKIT
    ? webkit.launch()
    : chromium.launch({ channel: "chrome" }));
  try {
    const page = await browser.newPage({
      serviceWorkers: "block",
      viewport: { width: 1366, height: 920 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/api/**", (r) => {
      if (r.request().method() === "GET") return r.continue();
      errors.push("Unexpected API request: " + r.request().method());
      return r.abort();
    });
    page.setDefaultTimeout(7000);
    const go = async (path = "") => {
      await page.goto(new URL(path, base).href);
      await page
        .locator(path.includes("atolye") ? "#code" : ".orbitSlot button")
        .first()
        .waitFor();
      await page.evaluate(() => document.fonts.ready);
    };
    const screen = async (name) => {
      if (process.env.SHOTS)
        await page.screenshot({
          path: process.env.SHOTS + "/" + name + ".png",
          fullPage: true,
        });
    };
    const btn = (name) => page.getByRole("button", { name, exact: true });
    // A center click misses 3D hit-testing regressions on the tilted card edges.
    const clickCard = async (card) => {
      await card.scrollIntoViewIfNeeded();
      const name = await card.locator(".subjectName").innerText();
      for (const selector of [".subjectArt, .orbitArt", ".subjectName", ".openCourse"]) {
        const box = await card.locator(selector).boundingBox();
        const x = box.x + box.width / 2, y = box.y + box.height / 2;
        await page.mouse.move(x, y, { steps: 4 });
        await card.evaluate((el) => Promise.allSettled(el.getAnimations().map(a => a.finished)));
        assert.ok(await card.evaluate((el, point) =>
          el.contains(document.elementFromPoint(...point)), [x, y]), name + " " + selector);
      }
      await page.mouse.down();
      await page.mouse.up();
    };
    const active = () =>
      page.locator('.orbitSlot[data-offset="0"] .subjectName').innerText();
    const noOverflow = async () =>
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
        page.url() + " " + page.viewportSize().width,
      );
    await go();
    await page.locator('.orbitSlot[style][data-offset="0"]').waitFor();
    const start = await active();
    await page.waitForFunction(
      (s) =>
        document.querySelector('.orbitSlot[data-offset="0"] .subjectName')
          ?.textContent !== s,
      start,
    );
    await page.waitForTimeout(980);
    await screen("Gecis");
    await page.waitForTimeout(1100);
    await btn("Hareketi durdur").click();
    assert.equal(
      await page
        .locator(".drift")
        .first()
        .evaluate((el) => getComputedStyle(el).animationPlayState),
      "paused",
    );
    await btn("Sonraki kart").click();
    await page.waitForFunction(
      (s) =>
        document.querySelector('.orbitSlot[data-offset="0"] .subjectName')
          ?.textContent === s,
      start,
    );
    await page.waitForTimeout(700);
    await btn("Hareketi başlat").click();
    for (const card of await page.locator(".track button").all()) {
      const name = await card.locator(".subjectName").innerText();
      await clickCard(card);
      await page.locator("dialog[open]").waitFor();
      assert.equal(await page.locator("dialog #panelTitle").innerText(), name);
      await page.keyboard.press("Escape");
    }
    await go("?alan=ogretmen");
    await btn("Hareketi durdur").waitFor();
    for (const [tool, path] of [
      ["Ders ayarları", "ders-ayarlari"],
      ["Karşılaştırma", "karsilastirma"],
      ["Mobil tahta", "tahta"],
      ["Materyallerim", "materyallerim"],
    ]) {
      await clickCard(page.locator(".studioTools").getByRole("button",{name:tool,exact:true}));
      await page.waitForURL((u) => u.searchParams.get("ekran") === path);
      await go("?alan=ogretmen");
    }
    for (const path of ["", "?alan=ogretmen", "atolye/?mod=katil"]) {
      await go(path);
      for (const width of [320, 360, 390, 600, 768, 912, 1024, 1440]) {
        await page.setViewportSize({ width, height: 840 });
        await page.waitForTimeout(80);
        await noOverflow();
        if (width === 390 && path.includes("ogretmen"))
          await screen("Mobil-ogretmen");
      }
    }
    await page.fill("#code", "aB3");
    await page.keyboard.press("Backspace");
    await page.locator("#code").evaluate((el) => {
      const clipboardData = new DataTransfer();
      clipboardData.setData("text/plain", "CD-12 34");
      el.dispatchEvent(
        new ClipboardEvent("paste", {
          clipboardData,
          bubbles: true,
          cancelable: true,
        }),
      );
    });
    assert.equal(await page.inputValue("#code"), "aBCD1234");
    assert.equal(await page.locator(".written").count(), 8);
    await screen("Kod");
    await page.setViewportSize({ width: 390, height: 844 });
    await screen("Kod-mobil");
    await go();
    await page.waitForTimeout(400);
    assert.equal(await page.locator(".cardGrid .subjectName").count(), 5);
    await btn("3B görünüm").click();
    let pos = await page.locator(".track").boundingBox();
    const x = pos.x + pos.width / 2,
      y = pos.y + pos.height / 2;
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x - 110, y, { steps: 9 });
    await page.mouse.up();
    await page.waitForTimeout(650);
    assert.equal(await active(), "Türkçe");
    assert.equal(await page.locator("dialog[open]").count(), 0);
    await page.locator('.orbitSlot[data-offset="0"] button').focus();
    await page.keyboard.press("ArrowRight");
    await page.waitForTimeout(650);
    assert.equal(await active(), "Fen Bilimleri");
    await page.keyboard.press("Enter");
    await page.locator("dialog[open]").waitFor();
    await page.keyboard.press("Escape");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.locator(".motionControl").waitFor({ state: "detached" });
    assert.deepEqual(errors, []);
    console.log(
      "PASS motion, pause, 5 course dialogs, 4 teacher screens, drag, keyboard, class code, responsive, reduced motion",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
