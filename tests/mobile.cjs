// Android Chrome and iPhone WebKit touch profiles. Run with python -m tests.mobile.
const { chromium, webkit, devices } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const origin = "http://127.0.0.1:18231";
const phone = "http://127.0.0.1:18232";
const dir = process.env.PAYDA_FIXTURES || "test-results";
const capture = async (p, name) => {
  await p.evaluate(() => document.fonts.ready);
  const overflow = await p.evaluate(() =>
    [
      ...document.querySelectorAll(
        "button:not([hidden]),.button, .tabs, .entry, .result, .page, video, .photobox, .shelf, .sample",
      ),
    ]
      .filter((e) => {
        const r = e.getBoundingClientRect();
        return r.width && (r.left < -1 || r.right > innerWidth + 1);
      })
      .map((n) => n.className || n.tagName),
  );
  assert.deepEqual(overflow, [], name);
  if (process.env.PAYDA_SHOTS)
    await p.screenshot({
      path: path.join(process.env.PAYDA_SHOTS, name + ".png"),
      fullPage: true,
      scale: "css",
    });
};
async function run(engine, profile, tag) {
  const b = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  try {
    console.log("START", profile);
    const desk = await b.newPage();
    desk.setDefaultTimeout(9500);
    await desk.request.post(origin + "/api/phone/stop", {
      headers: { origin: origin, "X-Payda-Control": "desktop" },
    });
    await desk.goto(origin);
    const btn = (page, name) => page.getByRole("button", { name, exact: true });
    await btn(desk, "Telefonda aç").click();
    await btn(desk, "QR kodu oluştur").click();
    await desk.locator("dialog img").waitFor({ timeout: 8000 });
    assert(
      await desk
        .locator("dialog img")
        .evaluate((i) => i.src.startsWith("data:image/png;base64,")),
    );
    const ctx = await b.newContext({
      ...devices[profile],
      hasTouch: true,
      isMobile: true,
    });
    const p = await ctx.newPage();
    p.setDefaultTimeout(9000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    // Keep multipart file streams intact. Emulate non-secure APIs on loopback.
    await p.addInitScript(() => {
      Object.defineProperty(window, "isSecureContext", { value: false });
      Object.defineProperty(navigator, "clipboard", { value: undefined });
      Object.defineProperty(crypto, "randomUUID", { value: undefined });
    });
    await p.goto(phone + "/#payda=" + process.env.PAYDA_TEST_PAIR);
    await p.getByText("Yerel servis hazır").waitFor();
    assert.equal(await p.evaluate(() => location.hash), "");
    assert.equal(await p.evaluate(() => isSecureContext), false);
    await capture(p, tag + "-home");
    const learn = origin + "/api/v1/learn";
    const lesson = await (await desk.request.get(learn + "/example")).json();
    for (const tag of Object.values(lesson.misconceptions)) {
      tag.hint = "Hangi tutarı başlangıç olarak kullandın?";
      tag.follow_up = "Öğretmene özel kontrol sorusu.";
    }
    const room = await (
      await desk.request.post(learn + "/publish", {
        data: { name: "8-A", lesson, approved: true },
      })
    ).json();
    await p.locator('a[href="/atolye/"]').tap();
    await p.fill("#code", room.code);
    assert.equal(await p.locator("#code").inputValue(), room.code);
    assert(await p.evaluate(() => !!sessionStorage.getItem("payda-phone")));
    const joined=p.waitForResponse("**/learn/rooms/*/join");
    await btn(p, "Başla →").tap();
    const studentPayload=await (await joined).text();
    for(const key of ["source_refs","misconceptions","follow_up","generation_id","Öğretmene özel"])
      assert(!studentPayload.includes(key));
    await p.locator("#answerForm").waitFor();
    for (const choice of ["100 TL", "80 TL", "30 TL", "198 TL"]) {
      if(choice==="198 TL"){
        await p.locator(".personalHint").waitFor();
        assert.match(await p.innerText(".personalHint"),/başlangıç/);
        assert(!(await p.innerText("body")).includes("Öğretmene özel"));
        await capture(p,tag+"-hint");
      }
      await p.locator("label.pick").filter({ hasText: choice }).tap();
      await p.locator("select").selectOption("sure");
      await btn(p, "Yanıtla →").tap();
    }
    await p.locator("#again").waitFor();
    const report = await (
      await desk.request.get(learn + "/rooms/" + room.code+"?include_insights=true", {
        headers: { "X-Owner": room.key },
      })
    ).json();
    assert.equal(report.routes.strategy, 1);
    assert.equal(report.outcomes.wrong_to_correct,1);
    assert.equal(report.recovery.rate,1);
    assert.equal(report.transfer_by_route.strategy.successful,1);
    assert.equal(report.transfer, 1);
    await p.locator("header a").tap();
    await p.getByText("Yerel servis hazır").waitFor();
    console.log("PASS", profile, "paired QR student and teacher report");
    // Run the workshop flow independently on machines without Turkish OCR.
    if (process.env.PAYDA_WORKSHOP_ONLY === "1") {
      assert.deepEqual(errors, []);
      return;
    }
    const button = (name) => btn(p, name);
    await button("Kamera").tap();
    const native = p.locator('input[capture="environment"]');
    assert.equal(await native.getAttribute("accept"), "image/*");
    await p.getByText("Telefon kamerası", { exact: true }).waitFor();
    await capture(p, tag + "-camera");
    await native.setInputFiles({
      name: "payda-test.png",
      mimeType: "image/png",
      buffer: require("node:fs").readFileSync(path.join(dir, "payda-test.png")),
    });
    await button("Kırp")
      .waitFor()
      .catch(async (e) => {
        console.error(
          errors,
          (await p.locator("main").innerText()).slice(0, 600),
        );
        throw e;
      });
    await p.setViewportSize({ width: 844, height: 390 });
    await capture(p, tag + "-landscape");
    await p.setViewportSize({ width: 320, height: 650 });
    await button("Kırp").tap();
    await capture(p, tag + "-crop");
    await button("Kırpmayı uygula").tap();
    await button("Kırp")
      .waitFor()
      .catch(async (e) => {
        console.error(
          errors,
          (await p.locator("main").innerText()).slice(0, 600),
        );
        throw e;
      });
    await button("Metni çıkar").tap();
    await p
      .locator(".page")
      .filter({ hasText: "12345" })
      .waitFor({ timeout: 10000 })
      .catch(async (e) => {
        console.log((await p.locator("main").innerText()).slice(0, 500));
        throw e;
      });
    await button("Taslak kaydedildi")
      .waitFor()
      .catch(async (e) => {
        console.log(await p.locator("main").innerText());
        throw e;
      });
    await capture(p, tag + "-ocr");
    await button("Yeni kaynak").tap();
    await button("Dosya seç").waitFor();
    await p.getByLabel("Kaynak dosyası").setInputFiles({
      name: "kaynak.pdf",
      mimeType: "application/pdf",
      buffer: require("node:fs").readFileSync(path.join(dir, "payda-test.pdf")),
    });
    await p.locator(".selected").filter({ hasText: "kaynak.pdf" }).waitFor();
    await button("Metni çıkar").tap();
    await p
      .locator(".page")
      .filter({ hasText: "12345" })
      .waitFor({ timeout: 10000 })
      .catch(async (e) => {
        console.log((await p.locator("main").innerText()).slice(0, 500));
        throw e;
      });
    assert.equal(await p.locator(".page").count(), 2);
    await button("Metin gir").tap();
    await p.getByLabel("Ders metni").fill("İletişim: test@example.org");
    await button("Metni çıkar").tap();
    await p.locator("mark").waitFor();
    await p.getByRole("checkbox").check();
    assert(
      !(await p.locator(".page").innerText()).includes("test@example.org"),
    );
    await button("Metni kopyala").tap();
    await p.getByLabel("Kopyalanacak metin").waitFor();
    assert(
      !(await p.getByLabel("Kopyalanacak metin").inputValue()).includes(
        "test@example.org",
      ),
    );
    await capture(p, tag + "-text");
    const download = p.waitForEvent("download");
    await button("JSON indir").tap();
    assert.equal((await download).suggestedFilename(), "payda-kaynak.json");
    await button("Taslak kaydedildi").waitFor();
    await p.reload();
    await p.getByText("Yerel servis hazır").waitFor();
    await p.locator(".draft").filter({ hasText: "payda-test" }).tap();
    await p.waitForFunction(
      () => document.querySelector(".photobox img")?.naturalWidth > 0,
    );
    await p.locator(".page").filter({ hasText: "12345" }).waitFor();
    await p
      .locator(".draft")
      .filter({ hasText: "İletişim: test@example.org" })
      .tap();
    assert.equal(
      await p.getByLabel("Ders metni").inputValue(),
      "İletişim: test@example.org",
    );
    assert.deepEqual(errors, []);
    await btn(desk, "Bağlantıyı kapat").click();
    await btn(desk, "QR kodu oluştur").waitFor();
    await p.waitForFunction(
      async () => {
        try {
          const result = await fetch("/api/health", {
            cache: "no-store",
            headers: {
              "X-Payda-Session": sessionStorage.getItem("payda-phone"),
            },
          });
          return !result.ok;
        } catch {
          return true;
        }
      },
      null,
      { timeout: 4500, polling: 250 },
    );
    console.log(
      "PASS",
      profile,
      "pairing, touch, native picker, landscape, 320px, crop, OCR, PDF, text, privacy, copy, export and draft recovery",
    );
    await ctx.close();
    const denied = await b.newPage({
      ...devices[profile],
      hasTouch: true,
      isMobile: true,
    });
    await denied.addInitScript(() => {
      Object.defineProperty(navigator, "mediaDevices", {
        value: {
          getUserMedia: () =>
            Promise.reject(new DOMException("denied", "NotAllowedError")),
        },
      });
    });
    await denied.goto(origin);
    await btn(denied, "Kamera").tap();
    await btn(denied, "Kamerayı aç").tap();
    await denied.getByText(/Kamera izni verilmedi/).waitFor();
    await denied.locator('input[capture="environment"]').setInputFiles({
      name: "payda-test.png",
      mimeType: "image/png",
      buffer: require("node:fs").readFileSync(path.join(dir, "payda-test.png")),
    });
    await btn(denied, "Kırp").waitFor();
    console.log("PASS", profile, "permission denial and file fallback");
  } finally {
    await b.close();
  }
}
(async () => {
  let failed = false;
  for (const [engine, profile, tag] of [
    [chromium, "Pixel 7", "android"],
    [webkit, "iPhone 13", "iphone"],
  ]) {
    if (process.env.PAYDA_ONLY && process.env.PAYDA_ONLY !== tag) continue;
    try {
      await run(engine, profile, tag);
    } catch (e) {
      console.error(profile, e.stack);
      failed = true;
    }
  }
  if (failed) process.exitCode = 1;
})();
