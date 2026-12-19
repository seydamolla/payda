"""Local-only development previews. No approval, storage or production export API."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from backend.output.answer_key import answer_key_pdf
from backend.output.board_generator import board_content
from backend.output.pdf_generator import worksheet_pdf
from backend.quality.models import Activity
from backend.quality.validator import validate

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/lab.css": ("lab.css", "text/css"),
          "/lab.js": ("lab.js", "text/javascript")}


def sample():
    return json.loads((ROOT.parent / "examples/library.json").read_text("utf8"))


def action(kind, data):
    if not isinstance(data, dict) or set(data) != {"context", "activity"}:
        raise ValueError("Beklenen alanlar activity ve context.")
    report = validate(**data)
    if kind == "check":
        return report.to_dict()
    if report.status == "BLOCKED":
        raise PermissionError("Önce engelleri düzeltin.")
    item = Activity.model_validate(data["activity"])
    if kind == "board":
        return board_content(item)
    if kind == "student_pdf":
        return worksheet_pdf(item, wide="wide_spacing" in data["context"].get("supports", []), preview=True)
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

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.send({}, code=403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 256_000:
                return self.send({"error":"İstek boyutu geçersiz."}, code=413)
            data = json.loads(self.rfile.read(size))
            result = action(self.path[1:], data)
        except (ValueError, PermissionError, RecursionError):
            return self.send({"error":"Veriyi, metin uzunluğunu ve yazı tipi desteğini kontrol edin."}, code=422)
        self.send(result, "application/pdf" if isinstance(result, bytes) else "application/json")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8765), Lab) as server:
        print("PAYDA Quality Lab   http://127.0.0.1:8765", flush=True)
        server.serve_forever()
