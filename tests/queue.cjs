// Use a disposable local database. PAYDA_LIVE exercises the configured Ollama model.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const url = process.env.PAYDA_BASE_URL || "http://127.0.0.1:8231/";
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  const p = await browser.newPage({ viewport: { width: 1280, height: 820 } });
  p.setDefaultTimeout(10000);
  const click = (name) => p.getByRole("button", { name, exact: true }).click();
  const dialog = p.getByRole("dialog");
  async function start() {
    await click("AI ile üret");
    await dialog.getByRole("checkbox").check();
    await click("Üretimi başlat");
  }
  try {
    await p.goto(url);
    await click("Karşılaştırma");
    await p.getByText(/Hazır örnek · 2 sabit/).waitFor();
    const original = () =>
      p
        .getByText("Denizlerdeki suyun buharlaşmasını sağlayan nedir?", {
          exact: true,
        })
        .waitFor();
    await original();
    await p.getByText("Soru 1 / 2", { exact: true }).waitFor();
    const generate = "**/api/v1/projects/*/generate";
    if (!process.env.PAYDA_LIVE) {
      for (const status of [409, 422]) {
        await p.route(
          generate,
          (r) => {
            const request = r.request().postDataJSON();
            return r.continue({
              postData: JSON.stringify({
                ...request,
                base_rev: status === 409 ? 1 : -1,
              }),
            });
          },
          { times: 1 },
        );
        await start();
        await dialog
          .getByRole("alert")
          .filter({ hasText: String(status) })
          .waitFor();
        await click("Kapat");
        await original();
      }
      for (const scenario of ["cancel", "timeout", "model"]) {
        let project_id,
          deleted = false;
        const job = "**/jobs/browser-test";
        await p.route(
          generate,
          (r) => {
            project_id = r.request().url().split("/").at(-2);
            return r.fulfill({
              status: 202,
              json: { job_id: "browser-test", status: "QUEUED" },
            });
          },
          { times: 1 },
        );
        await p.route(job, (r) => {
          if (r.request().method() === "DELETE") deleted = true;
          return r.fulfill({
            json: {
              project_id,
              status: deleted
                ? "CANCELLED"
                : scenario === "model"
                  ? "FAILED"
                  : "RUNNING",
              stage_message: "Test üretimi",
              progress_percent: 25,
              error_message: "Yerel model yanıt vermedi.",
            },
          });
        });
        if (scenario === "timeout") await p.clock.install();
        await start();
        if (scenario !== "model") {
          await dialog.getByText(/Test üretimi/).waitFor();
          if (scenario === "timeout") await p.clock.fastForward(121000);
          else await click("Üretimi iptal et");
        }
        await dialog
          .getByRole("alert")
          .filter({
            hasText:
              scenario === "model"
                ? /model yanıt vermedi/
                : scenario === "timeout"
                  ? /zaman aşımı/
                  : /iptal edildi/,
          })
          .waitFor();
        assert.equal(deleted, scenario !== "model");
        await p.unroute(job);
        await click("Kapat");
        await original();
      }
      console.log(
        "PASS 409/422, cancel, timeout, model unavailable preserve questions",
      );
      await click("Kaynaklara dön");
      await p.getByText("Örnek metinle dene").click();
      const input = p.getByLabel("Ders metni");
      const before = await input.inputValue();
      const after = before.replace(
        "Güneş, denizlerdeki suyu ısıtır.",
        "Güneş göldeki suyu ısıtır.",
      );
      assert.notEqual(before, after);
      await input.fill(after);
      await click("Metni çıkar");
      await click("Materyal hazırla");
      await p.getByLabel("Ders", { exact: true }).selectOption("Fen Bilimleri");
      await p.getByLabel("Öğrenme hedefi").fill("Su döngüsünü anlatmak");
      await click("Kaydet ve karşılaştır");
      await p.getByText(/Bu kaynak için henüz soru yok/).waitFor();
      assert.equal(
        await p.getByText(/Denizlerdeki suyun buharlaşmasını/).count(),
        0,
      );
      console.log(
        "PASS exact water example only, edited source has no preset questions",
      );
      return;
    }
    if (process.env.PAYDA_LIVE) {
      await click("Kaynaklara dön");
      await click("Metin gir");
      await p
        .getByLabel("Ders metni")
        .fill(
          "Deniz, kitapları yağmurdan korumak için çantasına koydu. Eve gelince kitapları kuru buldu.",
        );
      await click("Metni çıkar");
      await click("Materyal hazırla");
      await p.getByLabel("Materyal adı").fill("Neden sonuç");
      await p.getByLabel("Ders", { exact: true }).selectOption("Türkçe");
      await p.getByLabel("Sınıf", { exact: true }).selectOption("6");
      await p.getByLabel("Soru sayısı").fill("1");
      await p
        .getByLabel("Öğrenme hedefi")
        .fill("Metindeki neden sonuç ilişkisini açıklamak");
      await click("Kaydet ve karşılaştır");
      await p.getByText("Öğretmen içeriği", { exact: true }).waitFor();
    }
    const post = p.waitForResponse((r) => r.url().endsWith("/generate"));
    await start();
    const response = await post;
    assert.equal(response.status(), 202, await response.text());
    assert.equal(response.request().postDataJSON().base_rev, 2);
    await dialog
      .locator("h3,[role=alert]")
      .first()
      .waitFor({ timeout: 135000 });
    if (await dialog.getByRole("alert").count())
      throw Error(await dialog.innerText());
    await dialog.getByText("Revizyon 3", { exact: true }).waitFor();
    if (process.env.PAYDA_SHOTS)
      await p.screenshot({
        path: path.join(process.env.PAYDA_SHOTS, "queue.png"),
      });
    await click("Materyale uygula");
    await p.getByText("Yerel AI · Revizyon 3").waitFor();
    await p.locator(".mlMatch").first().waitFor();
    if (process.env.PAYDA_REGENERATE) {
      const previous = await p.locator(".mlMatch").first().innerText();
      const again = p.waitForResponse((r) => r.url().endsWith("/generate"));
      await click("Bu soruyu yeniden üret");
      await dialog.getByRole("checkbox").check();
      await click("Üretimi başlat");
      const retried = await again;
      assert.equal(retried.status(), 202, await retried.text());
      const body = retried.request().postDataJSON();
      assert.equal(body.base_rev, 3);
      assert.equal(body.variant_kind, "standard");
      assert(body.regenerate_item_id);
      await dialog
        .locator("h3,[role=alert]")
        .first()
        .waitFor({ timeout: 135000 });
      if (await dialog.getByRole("alert").count())
        throw Error(await dialog.innerText());
      await dialog.getByText("Revizyon 4", { exact: true }).waitFor();
      assert.equal(await dialog.locator("li").count(), 1);
      await click("Materyale uygula");
      await p.getByText("Yerel AI · Revizyon 4").waitFor();
      assert.equal(await p.locator(".mlMatch").first().innerText(), previous);
      console.log(
        "PASS regenerate one question, review, apply and source retained",
      );
    }
    console.log(
      "PASS server project, confirmed source, job 202, revision 3, source links",
    );
  } catch (e) {
    console.error((await p.locator("body").innerText()).slice(-700));
    throw e;
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
