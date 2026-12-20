// UI-only touch checks. Pair with a test-only loopback gateway or run on desktop localhost.
const { chromium, webkit, devices } = require("playwright");
const assert = require("node:assert/strict");
const paired = !!process.env.PAYDA_PAIR_BASE;
const origin =
  process.env.PAYDA_PAIR_BASE ||
  process.env.PAYDA_BASE_URL ||
  "http://127.0.0.1:8231";
const url = (path) => new URL(path, origin).href;
async function test(engine, device) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    const p = await browser.newPage({
      ...devices[device],
      serviceWorkers: "block",
    });
    const errors = [];
    p.on("pageerror", (err) => errors.push(err.message));
    p.on("response", (res) => {
      if (res.status() >= 400)
        errors.push(res.status() + " " + new URL(res.url()).pathname);
    });
    await p.route("**/api/**", (r) => {
      if (r.request().method() === "GET") return r.continue();
      errors.push("Unexpected write to server");
      return r.abort();
    });
    p.setDefaultTimeout(6500);
    const btn = (name) => p.getByRole("button", { name, exact: true });
    const workshop = () => p.locator(':is(.starts,.teacherLinks) a[href="/atolye/"]');
    async function visit(path, selector) {
      await p.goto(url(path));
      await p.locator(selector).first().waitFor();
      await p.evaluate(() => document.fonts.ready);
    }
    async function check(label, width, height, shot = false) {
      await p.setViewportSize({ width, height });
      await p.waitForTimeout(170);
      const out = await p.evaluate(() => {
        const bad = [];
        if (document.documentElement.scrollWidth > innerWidth + 1)
          bad.push("page");
        for (const el of document.querySelectorAll(
          "header a,header button,.teacherDock button,.sourceChoices button,.starts a,.teacherLinks a,.cardGrid button,.subjectName,.codeCells,.codeCells i,.hero h1,.mlTitle h1,.joinBody,.grid .card,.mlSetup,.mlCompare,.mlFilters,.workspace,dialog[open]",
        )) {
          const rect = el.getBoundingClientRect();
          if (
            !rect.width ||
            el.closest("dialog:not([open])") ||
            el.closest(".orbit:not(.cardGrid)")
          )
            continue;
          if (rect.left < -1 || rect.right > innerWidth + 1)
            bad.push(el.className || el.tagName);
          if (el.classList.contains("codeCells")) {
            const frame = el.parentElement.getBoundingClientRect();
            if (rect.left < frame.left - 1 || rect.right > frame.right + 1)
              bad.push("clipped class code");
          }
          if (el.classList.contains("subjectName")) {
            const outer = el.closest("button").getBoundingClientRect();
            if (
              rect.right > outer.right ||
              getComputedStyle(el).opacity === "0"
            )
              bad.push(el.textContent);
          }
        }
        return bad;
      });
      if (out.length) errors.push([label, width, height, out]);
      if (height <= 510) {
        const selectors = {
          Katil: ".joinBody form button",
          Gorevler: ".taskWorkshop",
          Atolye: "#mode2",
          Ogretmen: ".cardGrid [data-tool=folder]",
        };
        if (selectors[label]) {
          const box = await p.locator(selectors[label]).boundingBox();
          if (!box || box.y < -1 || box.y + box.height > height + 1)
            errors.push(["below fold", label, width, height, box]);
        }
      }
      if (shot && process.env.SHOTS && engine === chromium) {
        await p.waitForTimeout(300);
        await p.screenshot({
          path:
            process.env.SHOTS +
            "/" +
            label +
            "-" +
            (width > height ? "yatay" : "dikey") +
            ".png",
          fullPage: true,
          scale: "css",
        });
      }
    }
    await visit(
      "/" + (paired ? "#payda=" + process.env.PAYDA_PAIR_KEY : ""),
      ".cardGrid .subjectName",
    );
    if (paired) assert.equal(await p.evaluate(() => location.hash), "");
    const orientations = [
      [320, 568],
      [568, 320],
      [375, 667],
      [667, 375],
      [390, 844],
      [844, 390],
      [430, 932],
      [932, 430],
      [768, 1024],
      [1024, 768],
    ];
    async function rotate(name) {
      for (const [w, h] of orientations) {
        await check(name, w, h, w === 390 || h === 390);
        if (name === "Ogrenci" || name === "Ogretmen") {
          const bounds = await workshop().boundingBox();
          if (!bounds || bounds.y + bounds.height > h || bounds.height < 43)
            errors.push([name, w, h, "workshop", bounds]);
          if (w <= 900)
            assert.equal(
              await p.locator(".cardGrid .subjectName").count(),
              name === "Ogrenci" ? 5 : 4,
            );
        }
      }
      await check(name, 390, 844);
    }
    await rotate("Ogrenci");
    await btn("Görevlerim").tap();
    await p.locator("dialog[open] canvas").waitFor();
    await check("Gorevler", 390, 844, true);
    await check("Gorevler", 844, 390, true);
    await p.locator("dialog[open] .taskWorkshop").tap();
    await p.locator("#mode0").waitFor();
    await rotate("Atolye");
    await p.locator("#mode1").tap();
    await p.fill("#code", "A23BC456");
    await rotate("Katil");
    assert.equal(await p.inputValue("#code"), "A23BC456");
    await p.locator('.areaLinks a[href="/"]').tap();
    await p.locator(".cardGrid button[data-art='0']").tap();
    await p
      .locator('dialog[open] select[aria-label="Sınıf"]')
      .selectOption("7");
    await check("Ders", 844, 390, true);
    assert.equal(
      await p.locator('select[aria-label="Sınıf"]').inputValue(),
      "7",
    );
    await check("Ders", 390, 844, true);
    await p.locator(".catalog a").first().tap();
    await p.waitForFunction(
      () => document.querySelector("#gradeSelect")?.value === "7",
    );
    await check("Konu", 844, 390, true);
    await check("Konu", 390, 844, true);
    await p.locator('.areaLinks a[href*="ogretmen"]').tap();
    await p.locator(".studioTools .cardGrid").waitFor();
    await rotate("Ogretmen");
    await btn("3B görünüm").tap();
    await btn("Sonraki kart").tap();
    await check("Donus", 844, 390);
    await check("Donus", 390, 844);
    await btn("Tümünü göster").tap();
    for (const [label, tool, selector] of [
      ["Ayarlar", "setup", ".mlSetup"],
      ["Karsilastirma", "compare", ".mlCompare"],
      ["Tahta", "chalk", ".boardGate"],
      ["Materyaller", "folder", ".mlFilters"],
    ]) {
      await p.locator("[data-tool=" + tool + "]").tap();
      await p.locator(selector).waitFor();
      await check(label, 390, 844, true);
      await check(label, 844, 390, true);
      await check(label, 320, 568);
      await check(label, 568, 320);
      await visit("/?alan=ogretmen", ".studioTools .cardGrid");
    }
    await workshop().tap();
    await p.locator("#mode0").waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "PASS",
      device,
      paired ? "paired" : "desktop",
      "orientation, workshop, 5 subjects, grade, tasks, code, 4 teacher screens, 3D",
    );
  } finally {
    await browser.close();
  }
}
Promise.allSettled([test(chromium, "Pixel 7"), test(webkit, "iPhone 13")]).then(
  (results) => {
    for (const result of results)
      if (result.status === "rejected") {
        console.error(result.reason);
        process.exitCode = 1;
      }
  },
);
