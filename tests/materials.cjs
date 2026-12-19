const { chromium, webkit, devices } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const dir = process.env.PAYDA_FIXTURES || "test-results";
const url = process.env.PAYDA_BASE_URL || "http://127.0.0.1:8231/";
const out = process.env.PAYDA_SHOTS;

function generation(id) {
  const item = {
    order: 1,
    id: "q1",
    prompt: "Güneş hangi değişime yol açar?",
    source_refs: [{ source_id: id, block_id: "p1-b2" }],
    choices: ["Buharlaşma", "Donma"],
  };
  return {
    variants: [
      {
        id: "std",
        kind: "standard",
        label: "Standart",
        supports: {},
        estimated_pages: 1,
        items: [item],
      },
      {
        id: "support",
        kind: "supported",
        label: "Destekli",
        supports: { hints: true },
        estimated_pages: 1,
        items: [
          {
            ...item,
            id: "q2",
            prompt: "Su ısınınca ne olur?",
            teacher_answer: "BUHARLAŞMA.",
            hints: ["Denizleri düşün."],
          },
        ],
      },
    ],
    teacher_answer_keys: {
      standard: [
        {
          item_id: "q1",
          answer: "BUHARLAŞMA!",
          explanation: "Isı buharlaşmaya yol açar.",
          total_points: 5,
          rubric: [
            {
              criterion: "İlişki",
              points: 5,
              expected_evidence: "Isınma ve buharlaşma",
            },
          ],
        },
      ],
    },
    material_intros: { standard: "Metni okuyun." },
  };
}
async function suite(engine, tag, profile) {
  const b = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  const ctx = await b.newContext(
    profile
      ? { ...devices[profile], hasTouch: true, isMobile: true }
      : { viewport: { width: 1366, height: 880 } },
  );
  const p = await ctx.newPage();
  p.setDefaultTimeout(8500);
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  const button = (name) => p.getByRole("button", { name, exact: true });
  const go = async (name) => {
    if (profile) await button(name).tap();
    else await button(name).click();
  };
  const shot = async (name) => {
    await p.evaluate(() => document.fonts.ready);
    if (out)
      await p.screenshot({
        path: path.join(out, tag + "-" + name + ".png"),
        scale: "css",
        fullPage: true,
      });
    const over = await p.evaluate(() =>
      Array.from(
        document.querySelectorAll(
          "button, input:not([hidden]), select,textarea,.mlBox,.mlCard",
        ),
      )
        .filter((n) => {
          const r = n.getBoundingClientRect();
          return r.width > 1 && (r.left < -1 || r.right > innerWidth + 1);
        })
        .map((n) => n.className || n.tagName),
    );
    assert.deepEqual(over, [], name);
  };
  try {
    await p.goto(url);
    await p.getByText("Yerel servis hazır").waitFor();
    await p.evaluate(() => navigator.serviceWorker.ready.then(() => true));
    await p.waitForFunction(() => !!navigator.serviceWorker.controller);
    await shot("home");
    await go("Ders ayarları");
    await p.getByLabel("Materyal adı").waitFor();
    assert.equal(new URL(p.url()).searchParams.get("ekran"), "ders-ayarlari");
    await p.goBack();
    await go("Karşılaştırma");
    await button("Örneği kaydet").waitFor();
    await p.reload();
    await button("Örneği kaydet").waitFor();
    await go("Kaynaklara dön");
    await go("Mobil tahta");
    await p.getByText("Örnek tahta", { exact: true }).waitFor();
    await go("Sonraki soru");
    await shot("example-board");
    await go("Tahtadan çık");
    await go("Materyallerim");
    await p.getByText("İlk materyalinizi hazırlayın").waitFor();
    await go("Kaynaklara dön");
    assert.equal(p.url(), url);
    console.log(
      "PASS",
      tag,
      "empty library shortcuts, back, reload and demo board",
    );
    await p.getByLabel("Kaynak dosyası").setInputFiles({
      name: "ders.pdf",
      mimeType: "application/pdf",
      buffer: fs.readFileSync(path.join(dir, "payda-test.pdf")),
    });
    await go("PDF önizleme");
    await p.getByRole("img", { name: "PDF sayfası 1" }).waitFor();
    await go("Sonraki sayfa");
    await p.getByRole("img", { name: "PDF sayfası 2" }).waitFor();
    await go("Yakınlaştır");
    await p.getByText("%125", { exact: true }).waitFor();
    await go("Tahta modu");
    await button("Tahtadan çık").waitFor();
    await p.getByRole("img", { name: "PDF sayfası 2" }).waitFor();
    // PDF.js may replace the canvas after switching to board mode.
    await p.waitForFunction(() => {
      const c = document.querySelector(".pdf-sheet canvas");
      if (!c?.width || !c.height) return false;
      const pixels = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
      return pixels.some((x, i) => i % 4 === 0 && x < 100 && pixels[i + 3] > 0);
    }, null, { timeout: 5000 });
    assert(!(await p.locator(".shelf").isVisible()));
    await shot("pdf");
    await go("Tahtadan çık");
    await go("PDF önizlemeyi kapat");
    await go("Yeni kaynak");
    await p.getByText("Örnek metinle dene").click();
    await go("Metni çıkar");
    await go("Materyal hazırla");
    await p.getByLabel("Soru sayısı").fill("41");
    await go("Kaydet ve karşılaştır");
    await p
      .getByText(/1 ile 40/)
      .first()
      .waitFor();
    await p.getByLabel("Soru sayısı").fill("2");
    await p.getByLabel("Sınıf", { exact: true }).selectOption("6");
    await p.getByLabel("İpuçları").check();
    await p.getByLabel("İkinci dil desteği").check();
    await p.getByLabel("İkinci dil", { exact: true }).selectOption("tr");
    await p
      .getByText(/farklı olmalı/)
      .first()
      .waitFor();
    await p.getByLabel("İkinci dil", { exact: true }).selectOption("de");
    await p
      .locator("main")
      .getByRole("alert")
      .first()
      .waitFor({ state: "hidden" });
    await shot("lesson");
    await go("Kaydet ve karşılaştır");
    await button("AI isteğini indir").waitFor();
    await shot("compare");
    const download = p.waitForEvent("download");
    await go("AI isteğini indir");
    const request = JSON.parse(
      fs.readFileSync(await (await download).path(), "utf8"),
    );
    assert.equal(request.grade_level, 6);
    assert.equal(request.second_language, "de");
    assert(request.support_preferences.supported.hints);
    assert.equal(request.source_blocks.length, 3);
    const data = generation(request.project_id);
    if (out && tag === "desk") {
      fs.writeFileSync(
        path.join(out, "request-sample.json"),
        JSON.stringify(request),
      );
      fs.writeFileSync(
        path.join(out, "response-sample.json"),
        JSON.stringify(data),
      );
    }
    await go("AI çıktısı yükle");
    await p.getByLabel("JSON metni").fill("{}");
    await go("JSON’u kontrol et");
    assert(await button("İçe aktar").isDisabled());
    await p.getByLabel("AI çıktı dosyası").setInputFiles({
      name: "ai.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(data)),
    });
    await p.getByText(/Standart · 1 soru/).waitFor();
    await p.getByRole("checkbox").check();
    await go("İçe aktar");
    await go("Destekli");
    await p.getByText("Su ısınınca ne olur?").waitFor();
    await go("Standart");
    assert.equal(await p.locator(".mlMatch").count(), 1);
    await p.getByText("Öğretmen yanıtı", { exact: true }).click();
    await p.getByText("BUHARLAŞMA!").waitFor();
    await go("Soruyu düzenle");
    const secondChoice = p.getByLabel("Seçenek 2", { exact: true });
    await secondChoice.fill("  BUHARLAŞMA. ");
    await go("Kaydet");
    await p.getByText(/Seçenekler birbirinden farklı/).waitFor();
    await secondChoice.fill("Donma");
    await p.getByLabel("Soru metni").fill("Su ısınınca hangi değişim gerçekleşir?");
    await go("Kaydet");
    await go("İlk çıktıyı gör");
    await p.getByText("Güneş hangi değişime yol açar?").waitFor();
    await go("Düzenlenene dön");
    await go("Onayı incele");
    assert(await button("Onayla").isDisabled());
    await p.getByRole("checkbox").check();
    await go("Onayla");
    await go("Tahta modu");
    await p.getByRole("dialog", { name: "Ders tahtası" }).waitFor();
    assert(
      !/BUHARLAŞMA!|BUHARLAŞMA./.test(
        await p.locator("body").textContent(),
      ),
    );
    assert(!(await p.locator("header").isVisible()));
    await shot("board");
    await go("Tahtadan çık");
    await go("Kaynaklara dön");
    await p.getByLabel("Materyal seç").waitFor();
    await shot("saved-home");
    await go("Mobil tahta");
    await p.getByRole("dialog", { name: "Ders tahtası" }).waitFor();
    const boardLink = p.url();
    assert(new URL(boardLink).searchParams.get("materyal"));
    assert(
      !/BUHARLAŞMA!|BUHARLAŞMA./.test(
        await p.locator("body").textContent(),
      ),
    );
    await go("Tahtadan çık");
    await go("Materyallerim");
    await p.getByLabel("Onay durumu").selectOption("approved");
    await p.getByLabel("Materyal ara").fill("bilimleri");
    await button("Aç").waitFor();
    await shot("library");
    await ctx.setOffline(true);
    await p.reload({ waitUntil: "domcontentloaded" });
    await go("Aç");
    await button("Tahta modu").waitFor();
    await go("Ders ayarları");
    await p.getByLabel("Materyal adı").fill("Yeni başlık");
    await go("Ayarları kaydet");
    await button("Onayı incele").waitFor();
    assert.equal(await button("Tahta modu").count(), 0);
    await p.goto(boardLink);
    await button("Karşılaştırmaya git").waitFor();
    assert.equal(await p.getByRole("dialog").count(), 0);
    await shot("board-approval");
    await go("Örnek tahtayı aç");
    await p.getByText("Örnek tahta", { exact: true }).waitFor();
    await go("Tahtadan çık");
    await p.getByLabel("Materyal seç").waitFor();
    await go("Mobil tahta");
    await go("Karşılaştırmaya git");
    await p
      .getByRole("heading", { name: "Yeni başlık", exact: true })
      .waitFor();
    await go("Soru ekle");
    await p.getByLabel("Soru metni").fill("Ek soru");
    await go("Kaydet");
    await p.getByText("Ek soru", { exact: true }).waitFor();
    if (tag === "desk") {
      await go("Onayı incele");
      await p.getByRole("checkbox").check();
      await go("Onayla");
      await button("Tahta modu").waitFor();
      const other = await ctx.newPage();
      other.setDefaultTimeout(7000);
      await other.goto(url, { waitUntil: "domcontentloaded" });
      const clickOther = (name) =>
        other.getByRole("button", { name, exact: true }).click();
      await clickOther("Materyallerim");
      await clickOther("Aç");
      await clickOther("Soruyu düzenle");
      await other.getByLabel("Soru metni").fill("Yenilenmiş soru");
      await clickOther("Kaydet");
      await other.getByRole("button", { name: "Onayı incele" }).waitFor();
      await go("Tahta modu");
      await p.getByText(/onayı doğrulanamadı/).waitFor();
      assert.equal(await p.getByRole("dialog").count(), 0);
      await go("Ders ayarları");
      await p.getByLabel("Materyal adı").fill("Eski kayıt");
      await go("Ayarları kaydet");
      await p.getByText(/başka bir sekmede değişti/).waitFor();
      await go("Vazgeç");
      await other.close();
    }
    await go("Materyallerim");
    await go("Yeni başlık materyalini sil");
    await go("Vazgeç");
    await go("Yeni başlık materyalini sil");
    await go("Sil");
    await p.getByText("İlk materyalinizi hazırlayın").waitFor();
    await go("Kaynaklara dön");
    await p.locator(".draft").filter({ hasText: "ders" }).first().click();
    await go("PDF önizleme");
    await p.getByRole("img", { name: "PDF sayfası 1" }).waitFor();
    if (tag === "desk") {
      await go("PDF önizlemeyi kapat");
      await ctx.setOffline(false);
      await p.getByText("Yerel servis hazır").waitFor();
      await go("Metin gir");
      await p
        .getByLabel("Ders metni")
        .fill("Öğrenci iletişimi: private@example.org");
      await go("Metni çıkar");
      await p.getByRole("checkbox").check();
      await go("Karşılaştırma");
      await button("Örneği kaydet").waitFor();
      await go("Kaynaklara dön");
      assert(await p.getByRole("checkbox").isChecked());
      await go("Materyal hazırla");
      await p.getByLabel("Ders", { exact: true }).selectOption("Matematik");
      await p.getByLabel("Öğrenme hedefi").fill("Yeni konu hedefi");
      await go("Kaydet ve karşılaştır");
      await button("Onayı incele").waitFor();
      assert(await button("Onayı incele").isDisabled());
      assert(
        !(await p.locator("main").innerText()).includes("private@example.org"),
      );
      const maskedDownload = p.waitForEvent("download");
      await go("AI isteğini indir");
      const txt = fs.readFileSync(await (await maskedDownload).path(), "utf8");
      assert(
        txt.includes("[gizlendi]") && !txt.includes("private@example.org"),
      );
      await go("AI çıktısı yükle");
      data.findings = [
        {
          id: "test",
          code: "test",
          message: "Düzeltme gerekli",
          severity: "blocking",
          status: "OPEN",
        },
      ];
      await p.getByLabel("JSON metni").fill(JSON.stringify(data));
      await go("JSON’u kontrol et");
      await go("İçe aktar");
      await p.getByText(/Düzeltme gerekli/).waitFor();
      assert(await button("Onayı incele").isDisabled());
      await p.getByText(/referansları eşleşmedi/).waitFor();
      console.log(
        "PASS stale tab, edit invalidation, masked AI request and blocking findings",
      );
    }
    assert.deepEqual(errors, []);
    console.log(
      "PASS",
      tag,
      "PDF/board, form, generation JSON, comparison, edit, approval, offline library, delete and source recovery",
    );
  } catch (e) {
    console.log(
      tag,
      errors,
      (
        await p
          .locator("body")
          .innerText()
          .catch(() => "")
      ).slice(-850),
    );
    throw e;
  } finally {
    await b.close();
  }
}
(async () => {
  for (const [engine, tag, profile] of [
    [chromium, "desk"],
    [chromium, "pixel", "Pixel 7"],
    [webkit, "apple", "iPhone 13"],
  ]) {
    if (process.env.PAYDA_ONLY && process.env.PAYDA_ONLY !== tag) continue;
    try {
      await suite(engine, tag, profile);
    } catch (e) {
      console.error(tag, e.stack);
      process.exitCode = 1;
    }
  }
})();
