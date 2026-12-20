// Comprehensive Playwright Chrome test for workshop UI features:
// 1. 3 creation modes (#modePdf, #modeCamera, #modeTopic) + durable queue & fallback + 0 "Hazır örnek" buttons
// 2. Student personalized hint screen (#personalHintPanel) + 3 student AI assist buttons + error handling + XSS escaping
// 3. Live teacher dashboard (#liveRefreshToggle, 3s polling, live metrics, active_steps, outcomes, error_history, 3 teacher AI buttons, clean interval teardown)
// 4. Responsive layout checks at 1280px desktop and 360px mobile
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");

const lesson = structuredClone(
  require("../examples/percentage_misconceptions.json").lesson,
);
lesson.generation_method = "llm";
lesson.source_id = "ui-test-source";
lesson.misconceptions.Y1.hint = "İkinci oran hangi tutara uygulanır?";
lesson.misconceptions.Y1.follow_up = "İlk işlemden sonraki tutarı yaz.";

const origin = "http://localhost:18301";
const base = origin + "/atolye/";
const api = origin + "/api/v1/learn/";
const types = {
  "index.html": "text/html",
  "app.js": "application/javascript",
  "generation.js": "application/javascript",
  "review.js": "application/javascript",
  "style.css": "text/css",
};

async function assertNoOverflow(page, label) {
  const { scrollWidth, innerWidth } = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }));
  assert(
    scrollWidth <= innerWidth + 1,
    `Horizontal overflow on ${label}: scrollWidth=${scrollWidth} > innerWidth=${innerWidth}`,
  );
}

async function assertZeroPresetButtons(page) {
  assert.equal(
    await page.getByRole("button", { name: /hazır.*örne/i }).count(),
    0,
  );
}

async function mountStatic(page) {
  await page.route(base + "**", (route) => {
    const file =
      new URL(route.request().url()).pathname.split("/").at(-1) || "index.html";
    return route.fulfill({
      contentType: (types[file] || "text/plain") + "; charset=UTF-8",
      body: readFileSync(path.join(__dirname, "../frontend/public/atolye", file)),
    });
  });
}

async function testCreationModes(browser) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 820 } });
  page.setDefaultTimeout(7000);
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));

  const apiCalls = [];
  let jobPolls = 0;
  let topicsStatus = 200;

  await mountStatic(page);
  await page.route(origin + "/api/documents/extract", (route) =>
    route.fulfill({
      json: {
        title: "Ardışık Yüzde Notu",
        pages: [
          {
            number: 1,
            text: "100 TL önce %20 artar sonra %20 azalır. Yeni fiyat 96 TL olur.",
          },
        ],
        warnings: [{ kind: "email" }],
      },
    }),
  );

  await page.route(api + "**", (route) => {
    const req = route.request();
    const url = req.url().slice(api.length);
    const data = req.method() === "GET" ? null : req.postDataJSON();
    apiCalls.push({
      url,
      method: req.method(),
      data,
      headers: req.headers(),
    });
    if (url === "topics") {
      if (topicsStatus !== 200) {
        return route.fulfill({ status: topicsStatus, json: { detail: "Not found" } });
      }
      return route.fulfill({
        json: {
          subjects: [
            {
              subject: "Matematik",
              topics: ["Ardışık yüzde değişimleri", "Oran ve orantı"],
            },
            {
              subject: "Fen Bilimleri",
              topics: ["Kuvvet ve hareket", "Elektrik devreleri"],
            },
          ],
        },
      });
    }
    if (url === "generations" && req.method() === "POST") {
      if (data?.source_mode === "pdf") {
        return route.fulfill({
          status: 202,
          json: { id: "job-pdf-1", status: "QUEUED", stage: "QUEUED", progress: 15 },
        });
      }
      return route.fulfill({ status: 404, json: { detail: "No queue" } });
    }
    if (url === "generations/job-pdf-1" && req.method() === "GET") {
      jobPolls += 1;
      if (jobPolls === 1) {
        return route.fulfill({
          json: {
            id: "job-pdf-1",
            status: "RUNNING",
            stage: "QUESTION_GENERATION",
            progress: 55,
          },
        });
      }
      const queuedLesson = structuredClone(lesson);
      queuedLesson.initial.source_refs = [{ block_id: "B1", excerpt: "100 TL" }];
      return route.fulfill({
        json: {
          id: "job-pdf-1",
          status: "SUCCEEDED",
          result: { lesson: queuedLesson },
        },
      });
    }
    if (url === "generations/job-pdf-1/sources") {
      return route.fulfill({
        json: {
          blocks: [
            {
              block_id: "B1",
              text: "100 TL önce %20 artar sonra %20 azalır. Yeni fiyat 96 TL olur.",
            },
          ],
          by_step: {
            initial: [{ block_id: "B1", excerpt: "100 TL" }],
          },
        },
      });
    }
    if (url === "draft") {
      return route.fulfill({ json: lesson });
    }
    if (url === "publish") {
      return route.fulfill({ json: { code: "CAFE1234", key: "owner-key" } });
    }
    return route.fulfill({ status: 404, json: { detail: "Unknown" } });
  });

  // 1) PDF / Belge Yükle mode + durable job queue
  await page.goto(base);
  await assertZeroPresetButtons(page);
  await page.click("#mode0");
  await assertZeroPresetButtons(page);
  assert.equal(await page.locator("#modePdf").getAttribute("aria-pressed"), "true");
  assert.equal(await page.locator("#panelPdf").isVisible(), true);
  assert.equal(await page.locator("#panelCamera").isVisible(), false);
  assert.equal(await page.locator("#panelTopic").isVisible(), false);

  await page.locator("#file").setInputFiles({
    name: "ders.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("100 TL"),
  });
  await page.locator("#fileInfo").getByText(/1 sayfa aktarıldı/).waitFor();
  assert.match(await page.locator("#fileInfo").innerText(), /email/);
  assert.match(await page.locator("#source").inputValue(), /100 TL/);
  assert.equal(await page.locator("#goal").inputValue(), "Ardışık Yüzde Notu");
  await assertNoOverflow(page, "source-pdf-desktop");

  await page.click("#createLesson");
  await page.locator("#jobSteps").waitFor();
  await page.locator("[name=initial]").waitFor({ timeout: 8000 });
  const genCall = apiCalls.find((c) => c.url === "generations");
  assert(genCall, "Expected POST /api/v1/learn/generations");
  assert.equal(genCall.data.source_mode, "pdf");
  assert(genCall.headers["x-generation-key"], "Missing X-Generation-Key");
  assert(genCall.headers["idempotency-key"], "Missing Idempotency-Key");

  // 2) Camera / OCR mode (permission denied + live capture + file input)
  await page.addInitScript(() => {
    window.__cameraBehavior = "denied";
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: () => {
          if (window.__cameraBehavior === "denied") {
            return Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
          }
          const canvas = document.createElement("canvas");
          canvas.width = 64;
          canvas.height = 64;
          const ctx = canvas.getContext("2d");
          ctx.fillStyle = "#ffffff";
          ctx.fillRect(0, 0, 64, 64);
          return Promise.resolve(canvas.captureStream(1));
        },
      },
    });
  });

  await page.goto(base);
  await page.click("#mode0");
  await page.click("#modeCamera");
  assert.equal(await page.locator("#panelCamera").isVisible(), true);
  assert.equal(await page.locator("#cameraFile").getAttribute("accept"), "image/*");
  assert.equal(
    await page.locator("#cameraFile").getAttribute("capture"),
    "environment",
  );

  // Camera permission denied -> clear Turkish error
  await page.click("#openCamera");
  await page.locator("#cameraStatus").getByText(/Kamera izni verilmedi/).waitFor();

  // Live camera capture -> canvas JPEG -> /api/documents/extract
  await page.evaluate(() => {
    window.__cameraBehavior = "allow";
  });
  await page.click("#openCamera");
  await page.locator("#capturePhoto").waitFor({ state: "visible" });
  await page.click("#capturePhoto");
  await page.locator("#fileInfo").getByText(/1 sayfa aktarıldı/).waitFor();
  assert.match(await page.locator("#source").inputValue(), /100 TL/);
  assert.match(await page.locator("#cameraStatus").innerText(), /email/);

  // Camera file input OCR + submit with source_mode: "camera"
  await page.locator("#cameraFile").setInputFiles({
    name: "tahta.jpg",
    mimeType: "image/jpeg",
    buffer: Buffer.from("fake-jpg"),
  });
  await page.locator("#fileInfo").getByText(/1 sayfa aktarıldı/).waitFor();
  await page.click("#createLesson");
  await page.locator("[name=initial]").waitFor();
  const cameraDraft = apiCalls
    .filter((c) => c.url === "draft")
    .at(-1);
  assert.equal(cameraDraft.data.source_mode, "camera");

  // 3) Konu Seçimi mode (endpoint success + topic publish without manual #source)
  await page.goto(base);
  await page.click("#mode0");
  await page.click("#modeTopic");
  await page.locator("#panelTopic").waitFor({ state: "visible" });
  await page.locator("#subjectSelect option").first().waitFor({ state: "attached" });
  await page.selectOption("#subjectSelect", "Fen Bilimleri");
  await page.selectOption("#topicSelect", "Elektrik devreleri");
  await page.selectOption("#gradeSelect", "7");
  assert.equal(await page.locator("#goal").inputValue(), "Elektrik devreleri");
  assert.equal(await page.locator("#source").inputValue(), "");
  await assertNoOverflow(page, "source-topic-desktop");

  await page.click("#createLesson");
  await page.locator("[name=initial]").waitFor();
  const topicDraft = apiCalls.filter((c) => c.url === "draft").at(-1);
  assert.deepEqual(topicDraft.data, {
    source_mode: "topic",
    subject: "Fen Bilimleri",
    topic: "Elektrik devreleri",
    goal: "Elektrik devreleri",
    grade_level: "7",
  });
  // Ensure topic-based draft can publish cleanly without blocking on missing source text
  await page.fill("[name=room]", "7-B");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: /Onayla/ }).click();
  await page.locator("#openReport").waitFor();

  // 4) Konu Seçimi fallback when /api/v1/learn/topics returns 404 (fresh page to bypass cache)
  const fallbackPage = await browser.newPage({
    viewport: { width: 360, height: 800 },
  });
  fallbackPage.setDefaultTimeout(7000);
  fallbackPage.on("pageerror", (err) => errors.push(err.message));
  await mountStatic(fallbackPage);
  topicsStatus = 404;
  await fallbackPage.route(api + "**", (route) => {
    const req = route.request();
    const url = req.url().slice(api.length);
    if (url === "topics") {
      return route.fulfill({ status: 404, json: { detail: "Not found" } });
    }
    if (url === "draft") return route.fulfill({ json: lesson });
    return route.fulfill({ status: 404, json: { detail: "Unknown" } });
  });
  await fallbackPage.goto(base);
  await fallbackPage.click("#mode0");
  await fallbackPage.click("#modeTopic");
  await fallbackPage.locator("#subjectSelect option[value='İngilizce']").waitFor({
    state: "attached",
  });
  await fallbackPage.fill("#topicCustom", "Özel Kesir Problemleri");
  assert.equal(
    await fallbackPage.locator("#goal").inputValue(),
    "Özel Kesir Problemleri",
  );
  await assertNoOverflow(fallbackPage, "source-topic-mobile-360");
  await assertZeroPresetButtons(fallbackPage);

  assert.deepEqual(errors, []);
  await fallbackPage.close();
  await page.close();
  console.log("PASS 3 creation modes (PDF queue, Camera denied/capture/OCR, Topic API + 404 fallback + custom topic)");
}

async function testStudentHintScreen(browser) {
  const page = await browser.newPage({ viewport: { width: 360, height: 800 } });
  page.setDefaultTimeout(7000);
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));

  const aiCalls = [];
  let failAi = false;
  let finished = false;
  let assignmentAnswered = false;
  const assignmentCalls = [];

  await mountStatic(page);
  await page.route(api + "**", (route) => {
    const req = route.request();
    const url = req.url().slice(api.length);
    const data = req.method() === "GET" ? null : req.postDataJSON();
    if (url === "rooms/ABCDEF12/join") {
      return route.fulfill({
        json: {
          id: "attempt-xyz",
          step: "initial",
          skill: lesson.skill,
          question: {
            prompt: lesson.initial.prompt,
            options: [lesson.initial.correct, ...lesson.initial.wrong],
          },
        },
      });
    }
    if (url === "answer") {
      if (finished) {
        return route.fulfill({
          json: {
            id: "attempt-xyz",
            step: "done",
            skill: lesson.skill,
            scores: { initial: false, transfer: true },
            suggestion: "Çalışmaya devam et.",
          },
        });
      }
      return route.fulfill({
        json: {
          id: "attempt-xyz",
          step: "transfer",
          skill: lesson.skill,
          question: {
            prompt: lesson.transfer.prompt,
            options: [lesson.transfer.correct, ...lesson.transfer.wrong],
          },
          feedback: {
            correct: false,
            note: "İkinci yüzdeyi yeni tutar üzerinden hesaplamalısın.",
            route: "strategy",
            support: lesson.strategy,
            hint: lesson.misconceptions.Y1.hint,
          },
        },
      });
    }
    if (url === "assignments") {
      assignmentCalls.push({ url, headers: req.headers() });
      return route.fulfill({
        json: {
          items: [
            {
              id: "task-1",
              title: "Kişisel ödev",
              prompt: "60 TL önce %10 artarsa?",
              options: ["66 TL", "70 TL", "54 TL"],
              hint: "Başlangıç tutarını kullan.",
              answered: assignmentAnswered,
              ...(assignmentAnswered ? { correct: true } : {}),
            },
            ...(assignmentAnswered ? [{
              id: "task-2", title: "Pekiştirme testi", level: "orta",
              prompt: "Yeni görev", options: ["20 TL", "30 TL", "40 TL"],
              hint: "Ara tutarı düşün.", answered: false,
            }] : []),
          ],
        },
      });
    }
    if (url === "assignments/answer") {
      assignmentCalls.push({ url, data, headers: req.headers() });
      assignmentAnswered = true;
      return route.fulfill({ json: { correct: true } });
    }
    if (url === "ai-assist") {
      aiCalls.push({ data, headers: req.headers() });
      if (failAi) {
        return route.fulfill({
          status: 503,
          json: { detail: "Yerel yapay zekâ servisi şu an meşgul." },
        });
      }
      if (data.action === "explain_simpler") {
        return route.fulfill({
          json: {
            text: "100 TL önce 120 TL olur. Sonra 120 TL'nin %20'si düşülür. <script>window.__xss=1</script>",
          },
        });
      }
      if (data.action === "extra_hint") {
        return route.fulfill({
          json: {
            hint: "120 sayısının onda biri 12'dir, %20'si 24'tür.",
          },
        });
      }
      if (data.action === "similar_question") {
        return route.fulfill({
          json: {
            question: {
              prompt: "50 TL önce %20 artıp sonra %20 azalırsa kaç TL olur?",
              options: ["48 TL", "50 TL", "40 TL"],
              correct_index: 0,
              explanation: "50 TL → 60 TL → 48 TL olur.",
            },
          },
        });
      }
    }
    return route.fulfill({ status: 404, json: { detail: "Unknown" } });
  });

  await page.goto(base);
  await page.click("#mode1");
  await page.fill("#code", "ABCDEF12");
  await page.getByRole("button", { name: /^Başla →/ }).click();
  await page.locator("#answerForm").waitFor();

  await page.getByText("100 TL", { exact: true }).click();
  await page.locator("select").selectOption("sure");
  await page.getByRole("button", { name: /Yanıtla/ }).click();

  await page.locator("#personalHintPanel").waitFor();
  assert(
    (await page.locator("#personalHintPanel").getAttribute("class")).includes(
      "personalHintScreen",
    ),
  );
  assert.match(
    await page.locator("#personalHintPanel").innerText(),
    /İkinci oran hangi tutara uygulanır/,
  );
  assert.match(
    await page.locator("#personalHintPanel").innerText(),
    /Yöntem desteği/,
  );
  await assertNoOverflow(page, "student-hint-mobile-360");

  // Button 1: Daha basit anlat + XSS escape verification
  await page.click("#btnAiSimpler");
  await page.locator("#aiAssistBox").getByText(/100 TL önce 120 TL olur/).waitFor();
  assert.equal(await page.evaluate(() => window.__xss), undefined);
  assert.match(await page.locator("#aiAssistBox").innerText(), /<script>/);

  // Button 2: Ek ipucu ver
  await page.click("#btnAiHint");
  await page.locator("#aiAssistBox").getByText(/120 sayısının onda biri/).waitFor();

  // Button 3: Benzer soru üret -> interactive mini practice card
  await page.click("#btnAiPractice");
  await page.locator(".miniPracticeCard").waitFor();
  await page.locator(".miniOption").filter({ hasText: "48 TL" }).click();
  await page.locator(".miniFeedback").getByText(/Doğru!/).waitFor();

  assert.deepEqual(
    aiCalls.map((c) => c.data.action),
    ["explain_simpler", "extra_hint", "similar_question"],
  );
  for (const call of aiCalls) {
    assert.equal(call.headers["x-attempt"], "attempt-xyz");
  }

  // Error resilience (503)
  failAi = true;
  await page.click("#btnAiHint");
  await page.locator("#aiAssistBox.isError").getByText(/meşgul/).waitFor();
  assert.equal(await page.locator("#btnAiSimpler").isDisabled(), false);

  finished = true;
  await page.locator("#answerForm .pick").first().click();
  await page.locator("select").selectOption("sure");
  await page.getByRole("button", { name: /Yanıtla/ }).click();
  await page.getByText("ÇALIŞMA TAMAMLANDI").waitFor();
  assert.equal(await page.locator("#btnAiHint").count(), 0);
  await page.getByRole("button", { name: "Görevlerimi kontrol et" }).click();
  await page.getByText("60 TL önce %10 artarsa?").waitFor();
  assert.match(await page.locator("#assignmentList").innerText(), /Başlangıç tutarını kullan/);
  await page.getByRole("button", { name: "66 TL", exact: true }).click();
  await page.getByText("Yeni görev", { exact: true }).waitFor();
  assert.match(await page.locator("#assignmentList").innerText(), /Doğru/);
  assert.equal(await page.getByRole("button", { name: "66 TL", exact: true }).isDisabled(), true);
  assert.deepEqual(assignmentCalls.map((call) => call.url), [
    "assignments", "assignments/answer", "assignments",
  ]);
  assert.deepEqual(assignmentCalls[1].data, { id: "task-1", choice: 0 });
  assert(assignmentCalls.every((call) => call.headers["x-attempt"] === "attempt-xyz"));
  await assertNoOverflow(page, "student-assignments-mobile-360");
  await page.reload();
  await page.click("#mode1");
  await page.getByRole("button", { name: "Son görevlerimi aç" }).click();
  await page.getByText("Yeni görev", { exact: true }).waitFor();

  assert.deepEqual(errors, []);
  await page.close();
  console.log("PASS student personalized hint screen, 3 AI buttons, mini practice card, XSS escaping, 503 resilience");
}

async function testLiveTeacherDashboard(browser) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 820 } });
  page.setDefaultTimeout(7000);
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));

  let reportCalls = 0;
  const teacherAiCalls = [];
  const assignCalls = [];
  let invalidDraft = false;

  await mountStatic(page);
  await page.route(api + "**", (route) => {
    const req = route.request();
    const url = req.url().slice(api.length);
    const data = req.method() === "GET" ? null : req.postDataJSON();
    if (url === "rooms/BEEF5678?include_insights=true") {
      reportCalls += 1;
      const completed = reportCalls === 1 ? 3 : 4;
      const started = 5;
      return route.fulfill({
        json: {
          name: "8-A",
          skill: lesson.skill,
          started,
          in_progress: started - completed,
          completed,
          initial: 1,
          transfer: completed - 1,
          confident_errors: 2,
          routes: {
            direct: 1,
            foundation: 1,
            strategy: completed - 2,
            reading: 0,
          },
          recovery: { eligible: completed - 1, successful: completed - 2 },
          outcomes: {
            wrong_to_correct: completed - 2,
            wrong_to_wrong: 1,
            correct_to_correct: 1,
            correct_to_wrong: 0,
          },
          active_steps: {
            initial: 0,
            plain: 1,
            probe: started - completed - 1,
            transfer: 0,
          },
          wrong_choices_by_step: {
            initial: [{ id: "Y1", ad: "Oranları toplama", count: 3 }],
            plain: [],
            probe: [{ id: "Y2", ad: "Baz tutarı unutma", count: 1 }],
            transfer: [],
          },
          error_history: [
            {
              step: "initial",
              tag: "Y1",
              ad: "Oranları toplama",
              confidence: "sure",
              timestamp: "10:12",
            },
          ],
          listened: 1,
        },
      });
    }
    if (url === "ai-assist") {
      teacherAiCalls.push({ data, headers: req.headers() });
      if (data.action === "reteach") {
        return route.fulfill({
          json: {
            action: "reteach",
            text: "Ara tutarı tahtada adım adım gösterin.",
          },
        });
      }
      if (["reinforcement_test", "personal_homework"].includes(data.action)) {
        return route.fulfill({
          json: {
            action: data.action,
            draft_id: data.action + "-id",
            questions: [{
              prompt: "80 TL önce %25 artar sonra %20 azalırsa son tutar kaç TL olur?",
              options: ["84 TL", "80 TL", "76 TL"],
              correct_index: invalidDraft ? 3 : 1,
              hint: "Ara fiyatı kullan.",
              focus: "Y1",
            }],
          },
        });
      }
    }
    if (url === "assign") {
      assignCalls.push({ data, headers: req.headers() });
      return route.fulfill({ json: { assigned: 3 } });
    }
    return route.fulfill({ status: 404, json: { detail: "Unknown" } });
  });

  await page.addInitScript(() => {
    sessionStorage.setItem(
      "payda:room",
      JSON.stringify({ code: "BEEF5678", key: "teacher-secret" }),
    );
  });

  await page.clock.install();
  await page.goto(base);
  await page.click("#resume");
  await page.locator("#liveRefreshToggle").waitFor();

  assert.equal(
    await page.locator("#liveRefreshToggle").getAttribute("aria-pressed"),
    "true",
  );
  assert.equal(reportCalls, 1);

  const metricsText = await page.locator(".liveMetrics").innerText();
  assert.match(metricsText, /Başlayan/);
  assert.match(metricsText, /Şu an çözen/);
  assert.match(metricsText, /Tamamlanan/);
  assert.match(metricsText, /Son soruda doğru/);
  assert.match(metricsText, /Toparlanma oranı/);
  assert.match(metricsText, /Emin yanlış/);
  assert.match(await page.locator(".activeSteps").innerText(), /Sade soru/);
  assert.match(await page.locator(".errorHistory").innerText(), /Oranları toplama/);
  await assertNoOverflow(page, "teacher-report-desktop-1280");

  // 3 teacher AI buttons
  await page.getByRole("button", { name: "Eksik konuyu tekrar anlat", exact: true }).click();
  await page
    .locator("#teacherAiBox")
    .getByText(/Ara tutarı tahtada/)
    .waitFor();
  await page.getByRole("button", { name: "Pekiştirme testi oluştur", exact: true }).click();
  await page.locator("#teacherAiBox").getByText(/80 TL önce %25 artar/).waitFor();
  assert.match(await page.locator("#teacherAiBox").innerText(), /Doğru yanıt:\s*80 TL/);
  assert.equal(assignCalls.length, 0);
  await page.getByRole("button", { name: "Onayla ve gönder" }).click();
  await page.locator("#teacherAiBox").getByText(/3 oturuma/).waitFor();
  assert.equal(await page.getByRole("button", { name: "Onayla ve gönder" }).isDisabled(), true);
  await page.getByRole("button", { name: "Kişisel ödev ver", exact: true }).click();
  await page.locator("#teacherAiBox").getByText(/80 TL önce %25 artar/).waitFor();

  assert.deepEqual(
    teacherAiCalls.map((c) => c.data),
    [
      { action: "reteach", room_code: "BEEF5678" },
      { action: "reinforcement_test", room_code: "BEEF5678" },
      { action: "personal_homework", room_code: "BEEF5678" },
    ],
  );
  for (const call of teacherAiCalls) {
    assert.equal(call.headers["x-owner"], "teacher-secret");
  }

  // Advance virtual clock by 3.1s -> auto-refresh triggers in place and preserves #teacherAiBox!
  await page.clock.fastForward(3100);
  await page.locator(".liveMetrics").getByText("3 / 4").waitFor();
  assert.equal(reportCalls, 2);
  assert.match(
    await page.locator("#teacherAiBox").innerText(),
    /80 TL önce %25 artar/,
  );
  await page.getByRole("button", { name: "Onayla ve gönder" }).click();
  await page.locator("#teacherAiBox").getByText(/3 oturuma/).waitFor();
  assert.deepEqual(assignCalls.map((call) => call.data), [
    { room_code: "BEEF5678", draft_id: "reinforcement_test-id" },
    { room_code: "BEEF5678", draft_id: "personal_homework-id" },
  ]);
  assert(assignCalls.every((call) => call.headers["x-owner"] === "teacher-secret"));
  invalidDraft = true;
  await page.getByRole("button", { name: "Kişisel ödev ver", exact: true }).click();
  await page.locator("#teacherAiBox.isError").waitFor();
  assert.equal(await page.getByRole("button", { name: "Onayla ve gönder" }).count(), 0);

  // Toggle OFF -> stops polling
  await page.click("#liveRefreshToggle");
  assert.equal(
    await page.locator("#liveRefreshToggle").getAttribute("aria-pressed"),
    "false",
  );
  await page.clock.fastForward(6500);
  assert.equal(reportCalls, 2);

  // Toggle ON -> resumes, then navigate home -> cleanly clears interval!
  await page.click("#liveRefreshToggle");
  assert.equal(
    await page.locator("#liveRefreshToggle").getAttribute("aria-pressed"),
    "true",
  );
  await page.click("#back");
  await page.locator("#mode0").waitFor();
  const countAfterNav = reportCalls;
  await page.clock.fastForward(9500);
  assert.equal(reportCalls, countAfterNav, "Polling must stop after navigation!");

  // Check mobile 360px layout on report too
  await page.setViewportSize({ width: 360, height: 800 });
  await page.click("#resume");
  await page.locator("#liveRefreshToggle").waitFor();
  await assertNoOverflow(page, "teacher-report-mobile-360");

  assert.deepEqual(errors, []);
  await page.close();
  console.log("PASS live teacher dashboard, 3s polling, live metrics, 3 AI buttons, clean teardown, 360px/1280px responsive");
}

async function main() {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    await testCreationModes(browser);
    await testStudentHintScreen(browser);
    await testLiveTeacherDashboard(browser);
    console.log("ALL WORKSHOP UI FEATURE TESTS PASSED");
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
