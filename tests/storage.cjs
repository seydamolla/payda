const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict");
const url = new URL("/?alan=ogretmen", process.env.PAYDA_BASE_URL || "http://127.0.0.1:8231/").href;
async function suite(engine) {
  const browser = await engine.launch(
    engine === chromium ? { channel: "chrome" } : {},
  );
  const p = await browser.newPage({ viewport: { width: 360, height: 810 } });
  p.setDefaultTimeout(8500);
  const button = (name) => p.getByRole("button", { name, exact: true });
  try {
    await p.addInitScript(() => {
      window.writes = [];
      const put = IDBObjectStore.prototype.put;
      IDBObjectStore.prototype.put = function (value, ...args) {
        if (this.name === "drafts") {
          window.writes.push(value.file ? "blob" : "bytes");
          if (value.file instanceof Blob)
            throw new DOMException("Simulated file failure", "DataCloneError");
        }
        return put.call(this, value, ...args);
      };
      window.readDraft = (conflict = false) =>
        new Promise((resolve, reject) => {
          const open = indexedDB.open("payda-local");
          open.onsuccess = () => {
            const db = open.result;
            const tx = db.transaction("drafts", "readwrite");
            const store = tx.objectStore("drafts");
            const all = store.getAll();
            all.onsuccess = () => {
              const draft = all.result[0];
              if (conflict)
                put.call(store, {
                  ...draft,
                  updatedAt: Date.now() + 600000,
                  title: "Yeni sürüm",
                });
            };
            tx.oncomplete = () => {
              db.close();
              const draft = all.result[0];
              resolve([
                draft.title,
                draft.fileName,
                draft.fileType,
                Array.from(new Uint8Array(draft.fileBytes)),
              ]);
            };
            tx.onabort = () => reject(tx.error);
          };
        });
    });
    await p.goto(url);
    await p.getByText("Yerel servis hazır").waitFor();
    const buffer = Buffer.from("Türkçe dosya içeriği 49175");
    await p
      .getByLabel("Kaynak dosyası")
      .setInputFiles({ name: "deneme.txt", mimeType: "text/plain", buffer });
    await button("Taslak kaydedildi").waitFor();
    assert.deepEqual((await p.evaluate(() => window.writes)).slice(0, 2), [
      "blob",
      "bytes",
    ]);
    assert.deepEqual(await p.evaluate(() => window.readDraft()), [
      "deneme",
      "deneme.txt",
      "text/plain",
      [...buffer],
    ]);
    await p.reload();
    await p.locator(".draft").first().click();
    await button("Metni çıkar").click();
    await p.locator(".page").filter({ hasText: "49175" }).waitFor();
    await button("Taslak kaydedildi").waitFor();
    await p.reload();
    await p.locator(".draft").first().click();
    await p.getByLabel("Kaynak adı").waitFor();
    await p.evaluate(async () => {
      await window.readDraft(true);
      window.writes = [];
    });
    await p.getByLabel("Kaynak adı").fill("Eski sürüm");
    await button("Tekrar kaydet").waitFor();
    assert.deepEqual(await p.evaluate(() => window.writes), []);
    assert.equal((await p.evaluate(() => window.readDraft()))[0], "Yeni sürüm");
    console.log(
      "PASS",
      engine.name(),
      "DataCloneError, identical file, reload, text extraction, stale write rejected",
    );
  } catch (e) {
    console.error((await p.locator("body").innerText()).slice(-650));
    throw e;
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const engine of [webkit, chromium]) await suite(engine);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
