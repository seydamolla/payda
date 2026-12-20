// Run against the local production build, using an isolated browser context.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const url = new URL("/?alan=ogretmen", process.env.PAYDA_BASE_URL || "http://127.0.0.1:8231/").href;
const output = process.env.PAYDA_SHOTS;
(async () => {
  const browser = await chromium.launch({
    channel: process.env.PAYDA_BROWSER || "chrome",
    headless: true,
    args: [
      "--use-fake-device-for-media-stream",
      "--use-fake-ui-for-media-stream",
    ],
  });
  const ctx = await browser.newContext({
    viewport: { width: 1280, height: 820 },
    acceptDownloads: true,
  });
  const p = await ctx.newPage();
  p.setDefaultTimeout(10000);
  const errors = [];
  p.on("pageerror", (err) => errors.push(err.message));
  const button = (name) => p.getByRole("button", { name, exact: true });
  const open = async () => {
    await p.goto(url);
    await p.getByText("Yerel servis hazır").waitFor();
  };
  const shot = async (name) => {
    await p.evaluate(() => document.fonts.ready);
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    if (output)
      await p.screenshot({
        path: path.join(output, name + ".png"),
        fullPage: true,
      });
  };
  try {
    await open();
    await shot("desktop");
    await p.evaluate(() => navigator.serviceWorker.ready.then(() => true));
    await p.waitForFunction(() => navigator.serviceWorker.controller !== null);
    await button("Metin gir").click();
    const input = p.getByLabel("Ders metni");
    await input.pressSequentially("Fotosentez");
    assert.equal(await input.inputValue(), "Fotosentez");
    await input.fill("Fotosentez\n\nİletişim: ders@example.org");
    await button("Metni çıkar").click();
    await p.locator("mark").waitFor();
    assert.equal(await p.locator("mark").innerText(), "ders@example.org");
    await p.getByRole("checkbox").check();
    await p.getByLabel("Kaynak adı").fill("ders@example.org");
    const download = p.waitForEvent("download");
    await button("JSON indir").click();
    const text = fs.readFileSync(await (await download).path(), "utf8");
    assert(!text.includes("ders@example.org") && text.includes("[gizlendi]"));
    assert.equal(JSON.parse(text).title, "Ders kaynağı");
    await p.getByLabel("Kaynak adı").fill("");
    await shot("review");
    if (process.env.PAYDA_NO_OCR) {
      console.log("PASS OCR disabled, manual text");
      await button("Yeni kaynak").click();
      const buffer = require("node:child_process").execFileSync(
        process.env.PAYDA_PYTHON || "python",
        [
          "-c",
          "from reportlab.pdfgen.canvas import Canvas; import sys,io; f=io.BytesIO(); c=Canvas(f); c.drawString(50,700,'Metin katmanli PDF 97531'); c.save(); sys.stdout.buffer.write(f.getvalue())",
        ],
      );
      await p
        .getByLabel("Kaynak dosyası")
        .setInputFiles({
          name: "katman.pdf",
          mimeType: "application/pdf",
          buffer,
        });
      await button("Metni çıkar").click();
      await p.locator(".page").filter({ hasText: "97531" }).waitFor();
      await shot("no-ocr-pdf");
      console.log("PASS OCR disabled, text PDF");
      await button("Yeni kaynak").click();
      await p
        .getByLabel("Kaynak dosyası")
        .setInputFiles(path.join(process.env.PAYDA_FIXTURES, "payda-test.png"));
      await p
        .getByText(/Türkçe OCR kapalı/)
        .first()
        .waitFor();
      if (await button("Metni çıkar").isEnabled()) {
        await button("Metni çıkar").click();
        await p
          .getByRole("alert")
          .filter({ hasText: /Tesseract|OCR/ })
          .first()
          .waitFor();
      }
      await shot("no-ocr-scan");
      assert.deepEqual(errors, []);
      console.log("PASS OCR disabled, scan warning");
      return;
    }
    console.log("PASS input, highlights, masking and JSON");
    await ctx.setOffline(true);
    await p.getByLabel("Ders metni").fill("Çevrimdışı taslak denemesi");
    await button("Taslak kaydedildi").waitFor();
    await p.reload({ waitUntil: "domcontentloaded" });
    await p.getByText("Çevrimdışı taslak denemesi", { exact: true }).click();
    assert.equal(
      await p.getByLabel("Ders metni").inputValue(),
      "Çevrimdışı taslak denemesi",
    );
    await ctx.setOffline(false);
    await p.getByText("Yerel servis hazır").waitFor();
    const refresh = p.getByTitle("Ağ, yerel API ve OCR durumunu yenile");
    await p.route("**/api/health", (route) => route.abort());
    await refresh.click();
    await refresh.getByText("Servis kapalı").waitFor();
    await refresh.getByText("Ağ bağlı").waitFor();
    assert(await button("Metni çıkar").isDisabled());
    await p.unroute("**/api/health");
    await refresh.click();
    await p.getByText("Yerel servis hazır").waitFor();
    console.log("PASS API outage and recovery while browser stays online");
    await button("Yeni kaynak").click();
    await p.getByLabel("Kaynak dosyası").setInputFiles({
      name: "bozuk.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("not a PDF"),
    });
    await button("Metni çıkar").click();
    await p
      .locator("main")
      .getByRole("alert")
      .filter({ hasText: "uzantı" })
      .waitFor();
    await button("Yeni kaynak").click();
    console.log("PASS offline reload, local draft recovery, corrupt file");
    await p.setViewportSize({ width: 360, height: 844 });
    await shot("mobile");
    await button("Kamera").click();
    await button("Kamerayı aç").click();
    await button("Fotoğraf çek").waitFor();
    const cameraStopped = await p.evaluate(() => {
      const track = document
        .querySelector("video")
        .srcObject.getVideoTracks()[0];
      window.dispatchEvent(new Event("pagehide"));
      return track.readyState === "ended";
    });
    assert(cameraStopped);
    await button("Kamerayı aç").click();
    await button("Kamerayı değiştir").click();
    await button("Fotoğraf çek").click();
    await p.waitForFunction(
      () => document.querySelector(".photobox img")?.naturalWidth > 0,
    );
    await button("Sağa döndür").click();
    await p.waitForFunction(() => {
      const img = document.querySelector(".photobox img");
      return img && img.naturalHeight > img.naturalWidth;
    });
    await button("Kırp").click();
    await button("Kırpmayı uygula").click();
    await button("Kırp").waitFor();
    await shot("camera");
    await button("Yeni kaynak").click();
    console.log("PASS simulated camera, rotate, crop and mobile layout");
    if (process.env.PAYDA_FIXTURES) {
      for (const ext of ["png", "pdf"]) {
        await p
          .getByLabel("Kaynak dosyası")
          .setInputFiles(
            path.join(process.env.PAYDA_FIXTURES, "payda-test." + ext),
          );
        await button("Metni çıkar").click();
        await p
          .locator(".page")
          .filter({ hasText: "12345" })
          .first()
          .waitFor({ timeout: 50000 });
        assert.equal(await p.locator(".page").count(), ext === "pdf" ? 2 : 1);
        await button("Yeni kaynak").click();
      }
      console.log("PASS OCR photo and mixed PDF");
    }
    await p
      .getByRole("button", { name: /taslağını sil/ })
      .first()
      .click();
    await button("Sil").click();
    await button("Sil").waitFor({ state: "hidden" });
    assert.deepEqual(errors, []);
    console.log("PASS deletion and JS error checks");
  } catch (e) {
    console.log(
      await p
        .locator("body")
        .innerText()
        .catch(() => ""),
    );
    throw e;
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
