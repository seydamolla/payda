// End-to-end live full-stack Playwright test: Chrome <-> real FastAPI backend <-> mocked Groq and Gemini.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { spawn, execFileSync } = require("node:child_process");
const path = require("node:path");
const fs = require("node:fs");
const os = require("node:os");

const ROOT = path.resolve(__dirname, "..");
const PYTHON =
  process.env.PAYDA_PYTHON ||
  (fs.existsSync(path.join(ROOT, ".venv", "Scripts", "python.exe"))
    ? path.join(ROOT, ".venv", "Scripts", "python.exe")
    : "python");
const PORT = Number(process.env.PAYDA_E2E_PORT || 18231);
const BASE = `http://127.0.0.1:${PORT}`;
const URL_WORKSHOP = `${BASE}/atolye/`;

const SERVER_PY = `
import json, os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
import uvicorn
from backend import tutor
from backend.main import create_app

ROOT = Path(sys.argv[1])
PORT = int(sys.argv[2])
lesson_data = json.loads((ROOT / "examples" / "percentage_misconceptions.json").read_text(encoding="utf-8"))["lesson"]
lesson_data["generation_method"] = "llm"
lesson_data["misconceptions"]["Y1"]["hint"] = "İkinci yüzde hangi ara tutara uygulanıyor?"
lesson_data["misconceptions"]["Y2"]["hint"] = "Önce zamlı ara fiyatı hesapladın mı?"
lesson_data["misconceptions"]["Y3"]["hint"] = "İndirim adımını kaç kez uygulamalısın?"

def fake_generate(source, goal, **kwargs):
    progress = kwargs.get("progress")
    if progress:
        progress("SOURCE_ANALYSIS")
        progress("QUESTION_GENERATION")
        progress("SUPPORT_GENERATION")
        progress("VALIDATION")
    lesson = tutor.Lesson.model_validate(lesson_data)
    lesson.skill = goal
    blocks = tutor.split_source(source)
    first_block = blocks[0]
    for step in ("initial", "plain", "probe", "transfer"):
        q = getattr(lesson, step)
        q.source_refs = [tutor.SourceRef(block_id=first_block.block_id, excerpt=first_block.text)]
    lesson.selected_blocks = [first_block.block_id]
    lesson.source_id = "e2e-source"
    return lesson

class FakeCloud:
    def __init__(self, *a, **kw): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def list_model_names(self): return ["mock-groq"]
    def generate_structured(self, **kwargs):
        schema = kwargs["response_model"]
        fields = set(schema.model_fields)
        if "paragraphs" in fields:
            return schema.model_validate({"paragraphs": [
                "Ardışık yüzde değişimlerinde her oran bir önceki ara fiyat üzerinden hesaplanır.",
                "Bir ürüne önce zam yapıldığında yeni ara tutar başlangıç tutarından büyük olur.",
                "İkinci işlem olan indirim başlangıç fiyatından değil bu yeni ara fiyattan düşülür.",
            ]}), SimpleNamespace()
        if "options" in fields:
            context = json.loads(kwargs.get("prompt", "{}"))
            level = context.get("seviye")
            if level == "kolay" and any("50 TL değerinde" in old for old in context.get("kacinilacak_sorular", [])):
                amount, rate = 120, 50
            elif level == "kolay":
                amount, rate = 50, 20
            elif level == "orta":
                amount, rate = 80, 25
            elif level == "zor":
                amount, rate = 160, 25
            elif context.get("odak"):
                amount, rate = 120, 50
            else:
                amount, rate = 50, 20
            intermediate = amount * (100 + rate) // 100
            final = intermediate * (100 - rate) // 100
            return schema.model_validate({
                "prompt": f"{amount} TL değerinde bir ürüne önce %{rate} zam, sonra yeni fiyata %{rate} indirim yapılırsa son fiyat kaç TL olur?",
                "options": [f"{final} TL", f"{amount} TL", f"{amount * (100 - rate) // 100} TL"],
                "correct_index": 0,
                "hint": "Önce zamlı ara fiyatı bul, sonra ikinci oranı uygula.",
            }), SimpleNamespace()
        if set(schema.model_fields) == {"yontem"}:
            return schema.model_validate({"yontem": "İkinci oranı ara tutar üzerinden hesapla."}), SimpleNamespace()
        if "yontem" in schema.model_fields:
            return schema.model_validate({
                "yontem": "İkinci oranı ara tutar üzerinden hesapla.",
                "ornek": "Örneğin 50 TL önce %10 artınca 55 TL, ardından %20 azalınca 44 TL olur."
            }), SimpleNamespace()
        if '"sinif"' in kwargs.get("prompt", "") or "öğretmen" in kwargs.get("system", "").lower():
            return schema.model_validate({
                "text": "İkinci oranı ara tutar üzerinden hesapla. Örneğin 50 TL önce %10 artınca 55 TL, ardından %20 azalınca 44 TL olur."
            }), SimpleNamespace()
        return schema.model_validate({
            "text": "İlk işlemden sonra ara tutar değişir. İkinci oranı mutlaka yeni ara tutara uygula."
        }), SimpleNamespace()

tutor.generate = fake_generate
tutor.CloudClient = FakeCloud
tutor._model = lambda client, **kw: "mock-groq"
tutor.review_questions = lambda *a, **kw: None
tutor.synthesize_topic_source = lambda *a, **kw: (
    "Ardışık yüzde değişimlerinde her oran bir önceki ara fiyat üzerinden hesaplanır.\\n\\n"
    "Bir ürüne önce zam yapıldığında yeni ara tutar başlangıç tutarından büyük olur.\\n\\n"
    "İkinci işlem olan indirim başlangıç fiyatından değil bu yeni ara fiyattan düşülür."
)

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
app = create_app(Path(tmp.name) / "e2e.sqlite")
uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
`;

function makePdfBuffer() {
  return execFileSync(PYTHON, [
    "-c",
    `import io, sys
from reportlab.pdfgen.canvas import Canvas
buf = io.BytesIO()
c = Canvas(buf)
c.drawString(50, 700, "100 TL degerinde bir urune once %20 zam yapilir.")
c.showPage()
c.drawString(50, 700, "Sonra yeni fiyata %20 indirim uygulanir.")
c.showPage()
c.save()
sys.stdout.buffer.write(buf.getvalue())`,
  ]);
}

async function waitForServer() {
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`${BASE}/api/v1/health`);
      if (res.ok) return;
    } catch {}
    await new Promise((r) => setTimeout(r, 150));
  }
  throw new Error("Backend server failed to start on " + BASE);
}

async function main() {
  const server = spawn(PYTHON, ["-c", SERVER_PY, ROOT, String(PORT)], {
    cwd: ROOT,
    stdio: ["ignore", "pipe", "pipe"],
  });
  let stderr = "";
  server.stderr.on("data", (chunk) => {
    stderr += chunk.toString();
  });

  const browser = await chromium.launch({ channel: "chrome" });
  try {
    await waitForServer();

    const teacherCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const studentCtx = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const student2Ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const teacher = await teacherCtx.newPage();
    const student = await studentCtx.newPage();
    const student2 = await student2Ctx.newPage();
    for (const p of [teacher, student, student2]) {
      p.setDefaultTimeout(15000);
      p.on("pageerror", (e) => {
        throw e;
      });
    }

    // Exercise the role handoff through the exported web app.
    await teacher.goto(BASE);
    await teacher.getByRole("link", {name: /Öğretmen alanı/}).click();
    await teacher.getByRole("link", {name: "Etkinlik hazırla"}).click();
    assert.equal(await teacher.getByRole("button", { name: /hazır.*örne/i }).count(), 0);
    await teacher.locator("#modePdf").waitFor();
    await teacher.locator("#modeCamera").waitFor();
    await teacher.locator("#modeTopic").waitFor();

    // 2. Camera/OCR tab switches cleanly
    await teacher.click("#modeCamera");
    await teacher.locator("#cameraFile").waitFor();

    // 3. PDF upload -> real /api/documents/extract -> real /generations queue -> /sources -> /publish
    await teacher.click("#modePdf");
    await teacher.locator("#file").setInputFiles({
      name: "yuzde.pdf",
      mimeType: "application/pdf",
      buffer: makePdfBuffer(),
    });
    await teacher.locator("#fileInfo").getByText(/2 sayfa/).waitFor();
    await teacher.fill("#goal", "Ardışık yüzde değişimlerini hesaplama");
    await teacher.getByRole("button", { name: "Yapay zekâ ile hazırla" }).click();
    await teacher.locator('[name="initial"]').waitFor();
    await teacher.fill('[name="room"]', "8-A PDF");
    await teacher.getByRole("checkbox").check();
    await teacher.getByRole("button", { name: /Onayla/ }).click();
    await teacher.locator("#openReport").waitFor();
    const pdfRoomCode = (await teacher.locator("#code").innerText()).trim();
    assert.match(pdfRoomCode, /^[A-F0-9]{8}$/);

    // 4. Topic selection -> real GET /topics -> real /generations (source_mode="topic") -> /sources -> /publish
    await teacher.click("#brand");
    await teacher.click("#mode0");
    await teacher.click("#modeTopic");
    await teacher.locator("#subjectSelect").selectOption("Matematik");
    await teacher.locator("#topicSelect").selectOption("Ardışık Yüzde Değişimleri");
    await teacher.getByRole("button", { name: "Yapay zekâ ile hazırla" }).click();
    await teacher.locator('[name="initial"]').waitFor();
    await teacher.fill('[name="room"]', "8-B Konu");
    await teacher.getByRole("checkbox").check();
    await teacher.getByRole("button", { name: /Onayla/ }).click();
    await teacher.locator("#openReport").waitFor();
    const topicRoomCode = (await teacher.locator("#code").innerText()).trim();
    assert.match(topicRoomCode, /^[A-F0-9]{8}$/);
    const ownerKey = await teacher.evaluate(() => JSON.parse(sessionStorage.getItem("payda:room")).key);

    // 5. Student #1: wrong initial (100 TL, sure) -> wrong plain (100 TL) -> right probe (30 TL) -> personalized hint + 3 AI buttons -> finish transfer
    await student.goto(BASE);
    await student.getByRole("link", {name: "Sınıfa katıl"}).click();
    await student.fill("#code", topicRoomCode);
    await student.getByRole("button", { name: "Başla →" }).click();
    await student.locator("#answerForm").waitFor();
    await student.getByText("100 TL", { exact: true }).click();
    await student.locator('select[name="confidence"]').selectOption("sure");
    await student.getByRole("button", { name: /Yanıtla/ }).click();

    await student.getByText("Sade soru", { exact: true }).waitFor();
    await student.getByText("100 TL", { exact: true }).click();
    await student.locator('select[name="confidence"]').selectOption("sure");
    await student.getByRole("button", { name: /Yanıtla/ }).click();

    await student.getByText("Ön bilgi kontrolü", { exact: true }).waitFor();
    await student.getByText("30 TL", { exact: true }).click();
    await student.locator('select[name="confidence"]').selectOption("sure");
    await student.getByRole("button", { name: /Yanıtla/ }).click();

    await student.locator("#personalHintPanel").waitFor();
    await student.locator("#personalHintPanel").getByText("İkinci yüzde hangi ara tutara uygulanıyor?").waitFor();
    await student.click("#btnAiSimpler");
    await student.locator("#aiAssistBox").getByText("ara tutar").waitFor();
    await student.click("#btnAiHint");
    await student.locator("#aiAssistBox").getByText("ara tutar").waitFor();
    await student.click("#btnAiPractice");
    await student.locator("#aiAssistBox").getByRole("button", { name: "50 TL", exact: true }).waitFor();

    await student.getByText("198 TL", { exact: true }).click();
    await student.locator('select[name="confidence"]').selectOption("sure");
    await student.getByRole("button", { name: /Yanıtla/ }).click();
    await student.getByText("ÇALIŞMA TAMAMLANDI").waitFor();

    // 6. Student #2: join and leave in progress (started=2, in_progress=1, completed=1)
    await student2.goto(URL_WORKSHOP);
    await student2.click("#mode1");
    await student2.fill("#code", topicRoomCode);
    await student2.getByRole("button", { name: "Başla →" }).click();
    await student2.locator("#answerForm").waitFor();

    // 7. Live teacher panel: stats, live refresh toggle, error history, 3 AI buttons
    await teacher.click("#openReport");
    await teacher.locator("#liveRefreshToggle").waitFor();
    const reportText = await teacher.locator(".sheet").innerText();
    assert.match(reportText, /Başlayan\s+2/);
    assert.match(reportText, /Şu an çözen\s+1/);
    assert.match(reportText, /Tamamlanan\s+1/);
    assert.match(reportText, /Toparlanma oranı\s+%100/);
    assert.match(reportText, /Y1/);
    assert.match(reportText, /Son hata geçmişi/);

    await teacher.getByRole("button", { name: "Eksik konuyu tekrar anlat", exact: true }).click();
    await teacher.locator("#teacherAiBox").getByText("ara tutar").waitFor();
    await teacher.getByRole("button", { name: "Pekiştirme testi oluştur", exact: true }).click();
    await teacher.getByRole("button", { name: "Onayla ve gönder" }).waitFor();
    assert.match(await teacher.locator("#teacherAiBox").innerText(), /Doğru yanıt/);
    await student.getByRole("button", { name: "Görevlerimi kontrol et" }).click();
    await student.locator("#assignmentList").getByText(/Henüz görev/).waitFor();
    await teacher.getByRole("button", { name: "Onayla ve gönder" }).click();
    await teacher.locator("#teacherAiBox").getByText(/2 oturuma/).waitFor();

    await teacher.getByRole("button", { name: "Kişisel ödev ver", exact: true }).click();
    await teacher.getByRole("button", { name: "Onayla ve gönder" }).click();
    await teacher.locator("#teacherAiBox").getByText(/1 oturuma/).waitFor();

    await student.goto(BASE);
    await student.getByRole("button", {name: "Görevlerim"}).click();
    await student.getByRole("link", {name: "Görevleri kontrol et"}).click();
    await student.locator("#assignmentList").getByText("Kişisel ödev", { exact: true }).waitFor();
    await student.locator("#assignmentList").getByText("Pekiştirme testi", { exact: true }).waitFor();
    assert.doesNotMatch(await student.locator("#assignmentList").innerText(), /Doğru yanıt/);
    const attempt = await student.locator("#assignmentList .miniOption").first();
    await attempt.click();
    await student.locator("#assignmentList .miniFeedback").first().waitFor();

    // The other attempt had no errors and receives only the reinforcement test.
    await student2.getByText("96 TL", { exact: true }).click();
    await student2.locator('select[name="confidence"]').selectOption("sure");
    await student2.getByRole("button", { name: /Yanıtla/ }).click();
    await student2.getByText("198 TL", { exact: true }).click();
    await student2.locator('select[name="confidence"]').selectOption("sure");
    await student2.getByRole("button", { name: /Yanıtla/ }).click();
    await student2.getByRole("button", { name: "Görevlerimi kontrol et" }).click();
    await student2.locator("#assignmentList").getByText("Pekiştirme testi", { exact: true }).waitFor();
    assert.doesNotMatch(await student2.locator("#assignmentList").innerText(), /Kişisel ödev/);

    // 8. Verify backend /history recorded attempt_events & DELETE cleans everything up
    const histRes = await fetch(`${BASE}/api/v1/learn/rooms/${topicRoomCode}/history`, {
      headers: { "X-Owner": ownerKey },
    });
    assert.equal(histRes.status, 200);
    const hist = await histRes.json();
    assert.ok(hist.error_count >= 2, `Expected >=2 errors, got ${hist.error_count}`);
    assert.ok(hist.total_events >= 4, `Expected >=4 events, got ${hist.total_events}`);

    teacher.once("dialog", (d) => d.accept());
    await teacher.click("#close");
    await teacher.locator("#mode0").waitFor();
    const afterDelete = await fetch(`${BASE}/api/v1/learn/rooms/${topicRoomCode}/history`, {
      headers: { "X-Owner": ownerKey },
    });
    assert.equal(afterDelete.status, 403);

    console.log("PASS FULLSTACK E2E: PDF + Camera + Topic + Queue + Personalized Hints + 6 AI Buttons + Live Stats + History + Delete");
  } finally {
    await browser.close();
    server.kill();
    if (stderr && process.env.DEBUG_E2E) console.error(stderr);
  }
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
