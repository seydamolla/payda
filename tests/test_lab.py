from io import BytesIO
from copy import deepcopy

import pytest
from pypdf import PdfReader

from lab.server import action, sample


def test_sample_and_previews():
    data = sample()
    assert action("check", data)["status"] == "READY"
    for kind in ("student_pdf", "teacher_key"):
        pdf = action(kind, data)
        text = PdfReader(BytesIO(pdf)).pages[0].extract_text()
        assert "ONAYSIZ" in text
        assert ("13 kitap" in text) == (kind == "teacher_key")
    assert "13 kitap" not in str(action("board", data))


def test_locked_and_untrusted_input():
    data = deepcopy(sample())
    question = data["activity"]["questions"][0]
    question["prompt"] = question["prompt"].replace("45", "54")
    assert action("check", data)["status"] == "BLOCKED"
    for kind in ("student_pdf", "teacher_key", "board"):
        with pytest.raises(PermissionError):
            action(kind, data)
    with pytest.raises(ValueError):
        action("check", data | {"approved": True})


def test_local_http_boundary():
    import json
    from http.client import HTTPConnection
    from http.server import ThreadingHTTPServer
    from threading import Thread
    from lab.server import Lab

    with ThreadingHTTPServer(("127.0.0.1", 0), Lab) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for path, headers, expected in [
                ("/check", {}, 200), ("/check", {"Origin":"https://example.org"}, 403),
                ("/check", {"Host":"example.org"}, 403), ("/check", {"Content-Type":"text/plain"},403),
                ("/check", {"Content-Length":"300000"},413), ("/approve", {},422),
            ]:
                conn = HTTPConnection(*server.server_address, timeout=3)
                conn.request("POST", path, json.dumps(sample()), {"Content-Type":"application/json"} | headers)
                response = conn.getresponse()
                assert response.status == expected
                assert response.getheader("Cache-Control") == "no-store"
                response.read()
                conn.close()
        finally:
            server.shutdown()
            thread.join()


def test_lab_v4_tools_plan_board_pdf_and_repair():
    data = sample()
    opts = {"font_size": 16, "line_spacing": 1.8, "answer_lines": 5, "copies": 6, "duplex": True}
    plan = action("plan", data | {"options": opts})
    assert plan["duplex"] is True
    assert plan["total_pages"] >= 6
    assert plan["sheets"] <= plan["total_pages"]

    board_bytes = action("board_pdf", data)
    assert board_bytes.startswith(b"%PDF")
    board_reader = PdfReader(BytesIO(board_bytes))
    assert float(board_reader.pages[0].mediabox.width) > float(board_reader.pages[0].mediabox.height)
    assert "ONAYSIZ" in board_reader.pages[0].extract_text()
    assert "13 kitap" not in board_reader.pages[0].extract_text()

    student_bytes = action("student_pdf", data | {"options": {"font_size": 16, "copies": 2}})
    assert len(PdfReader(BytesIO(student_bytes)).pages) >= 2

    assert action("repair", data)["action"] == "none"

    bad = deepcopy(data)
    bad["activity"]["questions"][0]["prompt"] = bad["activity"]["questions"][0]["prompt"].replace("45", "54")
    with pytest.raises(PermissionError):
        action("plan", bad)
    with pytest.raises(PermissionError):
        action("board_pdf", bad)
    rep = action("repair", bad)
    assert rep["action"] == "regenerate"
    assert rep["targets"] and rep["targets"][0]["family_id"] == "q1"

    with pytest.raises(ValueError):
        action("student_pdf", data | {"options": {"approved": True}})
    with pytest.raises(ValueError):
        action("student_pdf", data | {"options": {"font_size": 30}})
    with pytest.raises(ValueError):
        action("student_pdf", data | {"extra": 1})
