"""Local-only development previews. No approval, storage or production export API."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from backend.output.answer_key import answer_key_pdf
from backend.output.board_generator import board_content, board_pdf, board_slides
from backend.output.layout import Layout
from backend.output.pdf_generator import worksheet_pdf
from backend.output.print_plan import measure_pages, plan_summary
from backend.quality.adapter import validate_variants
from backend.quality.models import Activity
from backend.quality.repair import repair_request
from backend.quality.validator import validate

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/lab.css": ("lab.css", "text/css"),
          "/lab.js": ("lab.js", "text/javascript")}
_OPTION_KEYS = {"font_size", "line_spacing", "answer_lines", "header", "copies", "duplex"}
_OPTION_ACTIONS = {"student_pdf", "teacher_key", "board", "board_pdf", "plan", "repair"}


def sample():
    return json.loads((ROOT.parent / "examples/library.json").read_text("utf8"))


def _parse_options(options, supports):
    if options is None:
        return Layout.from_supports(supports), 1, False
    if not isinstance(options, dict) or set(options) - _OPTION_KEYS:
        raise ValueError("Geçersiz baskı düzeni seçeneği.")
    base = Layout.from_supports(supports)
    font_size = options.get("font_size", base.font_size)
    line_spacing = options.get("line_spacing", base.line_spacing)
    answer_lines = options.get("answer_lines", base.answer_lines)
    header = options.get("header", base.header)
    copies = options.get("copies", 1)
    duplex = options.get("duplex", False)
    if isinstance(font_size, bool) or not isinstance(font_size, (int, float)):
        raise ValueError("Yazı boyutu sayısal olmalı.")
    if isinstance(line_spacing, bool) or not isinstance(line_spacing, (int, float)):
        raise ValueError("Satır aralığı sayısal olmalı.")
    if type(copies) is not int or not 1 <= copies <= 30:
        raise ValueError("Kopya sayısı 1–30 arasında bir tam sayı olmalı.")
    if type(duplex) is not bool:
        raise ValueError("Çift yön seçeneği doğru/yanlış olmalı.")
    layout = Layout(font_size=float(font_size), line_spacing=float(line_spacing),
                    answer_lines=answer_lines, header=header)
    return layout, copies, duplex


def _build_repair_payload(item: Activity, context: dict) -> dict:
    # Wrap the single-activity editor content into the V4 contract expected by repair_request.
    ctx_sources = context.get("sources", {})
    base_items = [
        {
            "family_id": q.id,
            "source_refs": [q.source_id] if q.source_id in ctx_sources else list(ctx_sources)[:1] or ["B1"],
            "prompt": q.prompt,
            "skill": q.skill,
            "hint": q.hint,
            "kind": q.kind,
        }
        for q in item.questions
    ]
    job = {
        "job_id": "lab-preview",
        "rev": 1,
        "status": "REVIEW",
        "findings": [],
        "variants": [
            {
                "id": "standard",
                "title": item.title,
                "subject": item.subject,
                "instruction": item.instruction,
                "adapted_text": item.adapted_text,
                "items": base_items,
            },
            {
                "id": "guided",
                "title": item.title,
                "subject": item.subject,
                "instruction": item.instruction,
                "adapted_text": item.adapted_text,
                "items": [dict(entry) for entry in base_items],
            },
        ],
        "teacher_keys": dict(item.answers),
    }
    result = validate_variants(job, context)
    req = repair_request(result, job, context, attempt=0)
    if req is None:
        return {"action": "none", "message": "Düzeltme gerektiren engel yok."}
    return req


def action(kind, data):
    if not isinstance(data, dict):
        raise ValueError("Beklenen alanlar activity ve context.")
    if kind == "check":
        if set(data) != {"context", "activity"}:
            raise ValueError("Beklenen alanlar activity ve context.")
        return validate(**data).to_dict()
    if kind not in _OPTION_ACTIONS:
        raise ValueError("Geçersiz işlem.")
    keys = set(data)
    if not {"context", "activity"}.issubset(keys) or keys - {"context", "activity", "options"}:
        raise ValueError("Beklenen alanlar activity ve context.")
    context = data["context"]
    activity = data["activity"]
    report = validate(activity, context)
    layout, copies, duplex = _parse_options(data.get("options"), context.get("supports", []))
    if kind == "repair":
        if report.status != "BLOCKED":
            return {"action": "none", "message": "Düzeltme gerektiren engel yok."}
        try:
            item = Activity.model_validate(activity)
        except Exception as exc:
            raise ValueError("Şema hatası için önce AI JSON alanlarını düzeltin.") from exc
        return _build_repair_payload(item, context)
    if report.status == "BLOCKED":
        raise PermissionError("Önce engelleri düzeltin.")
    item = Activity.model_validate(activity)
    if kind == "board":
        return board_content(item)
    if kind == "board_pdf":
        return board_pdf(board_slides(item), preview=True)
    if kind == "plan":
        pages = measure_pages(item, layout)
        return plan_summary([(item.title, pages, copies)], duplex=duplex)
    if kind == "student_pdf":
        return worksheet_pdf(item, copies=copies, wide=layout, preview=True)
    if kind == "teacher_key":
        return answer_key_pdf(item, preview=True)
    raise ValueError("Geçersiz işlem.")


class Lab(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never log lesson content.

    def send(self, data, mime="application/json", code=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") else ""))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", "http://" + host) == "http://" + host

    def do_GET(self):
        if not self.allowed():
            return self.send({}, code=403)
        if self.path == "/sample":
            return self.send(sample())
        if self.path not in ASSETS:
            return self.send({}, code=404)
        name, mime = ASSETS[self.path]
        self.send((ROOT / name).read_bytes(), mime)

    def reject_post(self, code):
        # Avoid a Windows TCP reset when a rejected request still has unread bytes.
        self.close_connection = True
        self.send({"error": "Geçersiz istek."}, code=code)
        self.connection.settimeout(0.15)
        try:
            self.rfile.read1(8192)
        except OSError:
            pass

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.reject_post(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 256_000:
                return self.reject_post(413)
            data = json.loads(self.rfile.read(size))
            result = action(self.path[1:], data)
        except (ValueError, PermissionError, RecursionError):
            return self.send({"error": "Veriyi, metin uzunluğunu ve yazı tipi desteğini kontrol edin."}, code=422)
        self.send(result, "application/pdf" if isinstance(result, bytes) else "application/json")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8765), Lab) as server:
        print("PAYDA Quality Lab   http://127.0.0.1:8765", flush=True)
        server.serve_forever()
