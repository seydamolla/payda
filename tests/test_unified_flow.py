"""Tests for unified source modes, topic synthesis, repair, history, stats, and AI assist."""

import json
import sqlite3
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend import learning, tutor, workshop_jobs
from backend.main import create_app
from tests.lesson_fixture import example

R = "/api/v1/learn"
J = R + "/generations"
KEY = {"X-Generation-Key": "g" * 32}


@pytest.fixture
def c(tmp_path):
    with TestClient(create_app(tmp_path / "unified.db"), base_url="http://localhost") as client:
        yield client, tmp_path / "unified.db"


def _llm_lesson():
    lesson = example()
    lesson.generation_method = "llm"
    for tag, hint in [
        ("Y1", "İkinci yüzdeyi hangi tabana uyguluyorsun?"),
        ("Y2", "İlk adımda tutar nasıl değişti?"),
        ("Y3", "İkinci adımı kaç kez uyguladın?"),
    ]:
        lesson.misconceptions[tag].hint = hint
        lesson.misconceptions[tag].follow_up = "Öğretmene özel değerlendirme sorusu?"
    return lesson


def _publish_room(client, lesson=None):
    data = (lesson or _llm_lesson()).model_dump()
    res = client.post(R + "/publish", json={"name": "8-A", "lesson": data, "approved": True})
    assert res.status_code == 201, res.text
    info = res.json()
    return info["code"], {"X-Owner": info["key"]}, data


def _answer(client, attempt, option_text, confidence="sure", listened=False):
    step = attempt["step"]
    res = client.post(
        R + "/answer",
        headers={"X-Attempt": attempt["id"]},
        json={
            "step": step,
            "choice": attempt["question"]["options"].index(option_text),
            "confidence": confidence,
            "listened": listened,
        },
    )
    assert res.status_code == 200, res.text
    return res.json()


def _wait_job(client, url, status="SUCCEEDED"):
    deadline = time.monotonic() + 10
    last = None
    while time.monotonic() < deadline:
        last = client.get(url, headers=KEY).json()
        if last["status"] == status:
            return last
        time.sleep(0.025)
    pytest.fail(f"Job did not reach {status}: {last}")


def test_topics_catalog_contains_five_subjects_and_no_questions(c):
    client, _ = c
    res = client.get(R + "/topics")
    assert res.status_code == 200
    subjects = res.json()["subjects"]
    names = {item["subject"] for item in subjects}
    assert names == {"Matematik", "Türkçe", "Fen Bilimleri", "Sosyal Bilgiler", "İngilizce"}
    for item in subjects:
        assert len(item["topics"]) >= 3
        assert {g for t in item["topics"] for g in t["grades"]} == set(range(1, 13))
        for topic in item["topics"]:
            assert topic["topic"] and topic["goal"]
            assert "?" not in topic["goal"]
            assert "options" not in topic and "correct" not in topic


@pytest.mark.parametrize("mode", ["text", "pdf", "camera"])
def test_unified_draft_accepts_text_pdf_camera(c, monkeypatch, mode):
    client, _ = c
    captured = {}

    def fake_generate(source, goal):
        captured["source"] = source
        captured["goal"] = goal
        return _llm_lesson()

    monkeypatch.setattr(tutor, "generate", fake_generate)
    payload = {
        "source": "100 TL önce %20 artar sonra yeni tutar %20 azalır.",
        "goal": "Ardışık yüzde değişimleri",
        "source_mode": mode,
    }
    res = client.post(R + "/draft", json=payload)
    assert res.status_code == 200, res.text
    assert captured["source"] == payload["source"]
    assert res.json()["generation_method"] == "llm"


def test_solo_topic_uses_provided_notes(c, monkeypatch):
    client, _ = c
    seen = []
    def generate(source, goal, *, grade_level):
        seen.append((source, goal, grade_level))
        return _llm_lesson()

    monkeypatch.setattr(tutor, "generate", generate)
    notes = "100 TL önce %20 artar sonra yeni tutar %20 azalır."
    result = client.post(R + "/solo", json={
        "source_mode": "topic", "source": notes, "grade_level": 7,
        "subject": "Matematik", "topic": "Yüzdeler", "goal": "Yüzde hesabı",
    })
    assert result.status_code == 200
    assert seen == [(notes, "Yüzde hesabı", 7)]


def test_draft_validation_for_topic_vs_text():
    with pytest.raises(ValueError):
        workshop_jobs.Draft(source="", goal="Yüzde hesabı")
    with pytest.raises(ValueError):
        workshop_jobs.Draft(source="", goal="Yüzde hesabı", source_mode="topic", topic="a")
    topic_draft = workshop_jobs.Draft(
        source="",
        goal="Yüzde hesabı yapar",
        source_mode="topic",
        subject="Matematik",
        topic="Ardışık Yüzde Değişimleri",
        grade_level=8,
    )
    assert topic_draft.is_topic_only()
    legacy = workshop_jobs.Draft(source="Kısa metin", goal="Hedef beceri")
    assert not legacy.is_topic_only()


@pytest.fixture(autouse=True)
def cloud_model(monkeypatch):
    monkeypatch.setattr(tutor, "_model", lambda client, **kw: "test")


class _FakeCloudClient:
    def __init__(self, handler, *args, **kwargs):
        self.handler = handler
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def reason_json(self, prompt):
        data = json.loads(prompt.split("\n", 1)[1])
        return {"reviews": [
            {"index": index, "correct": True, "appropriate": True, "feedback": ""}
            for index in range(1, len(data["questions"]) + 1)
        ]}

    def generate_structured(self, **kwargs):
        self.calls.append(kwargs)
        return self.handler(kwargs, len(self.calls)), SimpleNamespace()


def test_topic_generation_queue_synthesizes_and_exposes_blocks(c, monkeypatch):
    client, _ = c
    synth_text = [
        "Ardışık yüzde değişimlerinde her yeni oran bir önceki ara tutar üzerinden hesaplanır.",
        "Bir ürünün etiket fiyatı önce %20 zamlanırsa ara fiyat ilk değerin 1,2 katına ulaşır.",
        "Yeni fiyat üzerinden yapılan %20 indirim başlangıç değerinden değil zamlı ara fiyattan düşülür.",
    ]

    def handler(kwargs, call_num):
        return kwargs["response_model"].model_validate({"paragraphs": synth_text})

    monkeypatch.setattr(tutor, "CloudClient", lambda *a, **kw: _FakeCloudClient(handler))

    def fake_generate(source, goal, *, progress, grade_level):
        progress("QUESTION_GENERATION")
        assert grade_level == 8
        assert synth_text[0] in source and synth_text[1] in source and synth_text[2] in source
        lesson = _llm_lesson()
        lesson.initial.source_refs = [tutor.SourceRef(block_id="B1", excerpt=synth_text[0][:40])]
        lesson.plain.source_refs = [tutor.SourceRef(block_id="B1", excerpt=synth_text[0][:40])]
        lesson.probe.source_refs = [tutor.SourceRef(block_id="B2", excerpt=synth_text[1][:40])]
        lesson.transfer.source_refs = [tutor.SourceRef(block_id="B3", excerpt=synth_text[2][:40])]
        return lesson

    monkeypatch.setattr(tutor, "generate", fake_generate)

    res = client.post(
        J,
        headers={**KEY, "Idempotency-Key": "topic-1"},
        json={
            "source": "",
            "goal": "Ardışık yüzde değişimleri",
            "source_mode": "topic",
            "subject": "Matematik",
            "topic": "Ardışık Yüzde Değişimleri",
            "grade_level": 8,
        },
    )
    assert res.status_code == 202, res.text
    url = res.headers["location"]
    job = _wait_job(client, url, "SUCCEEDED")
    assert job["progress"] == 100
    sources = client.get(url + "/sources", headers=KEY).json()
    assert [b["block_id"] for b in sources["blocks"]] == ["B1", "B2", "B3"]
    assert sources["by_step"]["transfer"][0]["block_id"] == "B3"


def test_model_repair_runs_on_memorization_error(monkeypatch):
    source_text = (
        "Fotosentez sürecinde yeşil bitkiler güneş ışığını kullanarak besin üretir.\n\n"
        "Klorofil molekülü yapraklara yeşil rengini verir ve ışığı emer.\n\n"
        "Stomalar yaprak yüzeyinde gaz alışverişini sağlayan gözeneklerdir."
    )
    mem_calls = []
    repair_errors = []

    def fake_memorization(lesson, source):
        mem_calls.append(lesson.initial.prompt)
        if "ezber" in lesson.initial.prompt.casefold():
            return "initial sorusu kaynağı doğrudan kopyalamış."
        return None

    monkeypatch.setattr(tutor, "_memorization_error", fake_memorization)
    monkeypatch.setattr(
        tutor,
        "source_context",
        lambda client, source, goal: {
            "kaynak": source,
            "hedef": goal,
            "toplam_blok": 3,
            "seçilen": ["B1", "B2", "B3"],
        },
    )
    monkeypatch.setattr(tutor, "similar_pairs", lambda client, installed, prompts: [])

    bad_questions = {
        "initial": {
            "evidence": "B1",
            "prompt": "Yeşil bitkiler güneş ışığını kullanarak hangi ezber süreciyle besin üretir?",
            "correct": "Fotosentez",
            "wrong": ["Solunum", "Buharlaşma"],
            "explanation": "Bitkiler ışık enerjisiyle kendi besinini üretir.",
        },
        "probe": {
            "evidence": "B2",
            "prompt": "Yapraklarda ışığı emerek yeşil renk veren madde nedir?",
            "correct": "Klorofil",
            "wrong": ["Nişasta", "Selüloz"],
            "explanation": "Işık enerjisi yeşil pigment tarafından soğurulur.",
        },
        "transfer": {
            "evidence": "B3",
            "prompt": "Yaprak yüzeyinde gaz giriş çıkışını düzenleyen yapı hangisidir?",
            "correct": "Stoma",
            "wrong": ["Kök", "Gövde"],
            "explanation": "Gaz alışverişi gözeneklerden gerçekleşir.",
        },
    }
    good_questions = {
        **bad_questions,
        "initial": {
            **bad_questions["initial"],
            "prompt": "Bir bitkinin ışık yardımıyla kendi besinini üretmesine ne ad verilir?",
        },
    }
    guidance_payload = {
        "reading": "Önce canlı türünü, ardından enerji kaynağını işaretle.",
        "foundation": "Bitkilerin kendi besinlerini yapraklarda ürettiğini hatırla.",
        "strategy": "Verilen yapı ile görevini eşleştirerek seçeneği ele.",
        "initial": [
            {"ad": "Süreç karışımı", "note": "Üretim ve tüketim ayrımı.", "hint": "Bu süreç besin üretir mi?", "follow_up": "Işık enerjisi burada nasıl kullanılır?"},
            {"ad": "Hal değişimi", "note": "Biyolojik süreç ayrımı.", "hint": "Su kaybıyla besin oluşur mu?", "follow_up": "Hangi canlılar bu olayı yapar?"},
        ],
        "probe": [
            {"ad": "Depo maddesi", "note": "Pigment ayrımı.", "hint": "Hangi madde ışığı yakalar?", "follow_up": "Yaprağa rengi veren nedir?"},
            {"ad": "Hücre çeperi", "note": "Destek yapısı ayrımı.", "hint": "Destek doku ışık emer mi?", "follow_up": "Rengi veren yapı hangisi?"},
        ],
        "transfer": [
            {"ad": "Toprak organı", "note": "Gaz alışverişi ayrımı.", "hint": "Bu organ havayla temas eder mi?", "follow_up": "Hava alışverişi nerede olur?"},
            {"ad": "Taşıma organı", "note": "Gözenek ayrımı.", "hint": "Bu yapı maddeyi mi taşır?", "follow_up": "Yaprak yüzeyindeki açıklık nedir?"},
        ],
    }

    def handler(kwargs, call_num):
        model_cls = kwargs["response_model"]
        name = model_cls.__name__
        if name == "_Questions":
            if call_num == 1:
                return model_cls.model_validate(bad_questions)
            repair_errors.append(kwargs["prompt"])
            return model_cls.model_validate(good_questions)
        if name == "_PlainPrompt":
            return model_cls.model_validate({"prompt": "Bitki ışıkla ne yapar?"})
        if name == "_Answers":
            return model_cls.model_validate(
                {
                    "initial": "Fotosentez",
                    "probe": "Klorofil",
                    "transfer": "Stoma",
                    "plain": "Fotosentez",
                }
            )
        if name == "_Guidance":
            return model_cls.model_validate(guidance_payload)
        raise AssertionError(f"Unexpected schema {name}")

    monkeypatch.setattr(tutor, "CloudClient", lambda *a, **kw: _FakeCloudClient(handler))
    lesson = tutor.generate(source_text, "Bitkilerde madde ve enerji dönüşümü")
    assert lesson.initial.prompt == good_questions["initial"]["prompt"]
    assert len(mem_calls) >= 2
    assert repair_errors and "kopyalamış" in repair_errors[0]


def test_attempt_events_history_live_stats_and_cleanup(c):
    client, db_path = c
    code, owner, lesson = _publish_room(client)
    path = f"{R}/rooms/{code}"

    s1 = client.post(path + "/join").json()
    s1 = _answer(client, s1, lesson["initial"]["wrong"][0], confidence="sure", listened=True)
    assert s1["step"] == "plain"
    s1 = _answer(client, s1, lesson["plain"]["correct"], confidence="sure")
    assert s1["feedback"]["hint"] == lesson["misconceptions"]["Y1"]["hint"]
    assert "Öğretmene özel" not in json.dumps(s1, ensure_ascii=False)
    assert "source_refs" not in json.dumps(s1, ensure_ascii=False)
    assert "note" in s1["feedback"] and "Destek yolu:" not in s1["feedback"]["note"]
    s1 = _answer(client, s1, lesson["transfer"]["correct"], confidence="sure")
    assert s1["step"] == "done"

    # Second student stays in progress on plain step
    s2 = client.post(path + "/join").json()
    s2 = _answer(client, s2, lesson["initial"]["wrong"][1], confidence="guess")
    assert s2["step"] == "plain"

    stats = client.get(path, headers=owner).json()
    assert stats["started"] == 2
    assert stats["completed"] == 1
    assert stats["in_progress"] == 1
    assert stats["active_steps"] == {"plain": 1}
    assert stats["recovery"] == {"eligible": 1, "successful": 1, "rate": 1.0}
    assert stats["error_history"]["total_errors"] == 2
    assert stats["error_history"]["by_step"]["initial"]["errors"] == 2
    assert len(stats["error_history"]["recent_errors"]) == 2

    # History requires owner key
    assert client.get(path + "/history").status_code == 422
    assert client.get(path + "/history", headers={"X-Owner": "wrong"}).status_code == 403
    hist = client.get(path + "/history", headers=owner).json()
    assert hist["total_events"] == 4
    assert hist["error_count"] == 2
    assert hist["by_step"]["initial"]["errors"] == 2
    for ev in hist["events"]:
        assert "attempt" not in ev

    # Verify completed practice.state stays minimal and privacy-safe
    with sqlite3.connect(db_path) as db:
        states = db.execute("SELECT state FROM practice WHERE room = ?", (code,)).fetchall()
        done_states = [json.loads(s[0]) for s in states if json.loads(s[0])["step"] == "done"]
        assert len(done_states) == 1
        assert set(done_states[0]) == {"step", "scores", "route", "confidence", "tags", "listened"}
        assert db.execute("SELECT COUNT(*) FROM attempt_events WHERE room = ?", (code,)).fetchone()[0] == 4

    # Deleting room also removes attempt_events
    assert client.delete(path, headers=owner).status_code == 200
    with sqlite3.connect(db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM attempt_events WHERE room = ?", (code,)).fetchone()[0] == 0


def test_ai_assist_all_six_actions_and_leak_repair(c, monkeypatch):
    client, _ = c
    code, owner, lesson = _publish_room(client)
    attempt = client.post(f"{R}/rooms/{code}/join").json()
    attempt_hdr = {"X-Attempt": attempt["id"]}

    # Auth guards
    assert client.post(R + "/ai-assist", json={"action": "extra_hint"}).status_code == 403
    assert client.post(R + "/ai-assist", json={"action": "class_summary"}).status_code == 422
    assert client.post(
        R + "/ai-assist",
        headers={"X-Owner": "invalid"},
        json={"action": "class_summary", "room_code": code},
    ).status_code == 403

    # Student 1: explain_simpler leaks answer on attempt 1, succeeds after repair on attempt 2
    leak_calls = []

    def leak_then_fix(kwargs, call_num):
        leak_calls.append(kwargs["system"])
        text = (
            "Doğru cevap 96 TL olur."
            if call_num == 1
            else "Önce ilk değişimi uygula, ardından ikinci oranı yeni tutara göre düşün."
        )
        return kwargs["response_model"].model_validate({"text": text})

    monkeypatch.setattr(tutor, "CloudClient", lambda *a, **kw: _FakeCloudClient(leak_then_fix))
    res = client.post(R + "/ai-assist", headers=attempt_hdr, json={"action": "explain_simpler"})
    assert res.status_code == 200, res.text
    assert "96 TL" not in res.json()["text"]
    assert len(leak_calls) == 2

    # Student 2: extra_hint
    monkeypatch.setattr(
        tutor,
        "CloudClient",
        lambda *a, **kw: _FakeCloudClient(
            lambda kwargs, n: kwargs["response_model"].model_validate(
                {"text": "İkinci yüzdeyi hangi ara tutar üzerinden hesaplamalısın?"}
            )
        ),
    )
    res = client.post(R + "/ai-assist", headers=attempt_hdr, json={"action": "extra_hint"})
    assert res.status_code == 200
    assert res.json()["action"] == "extra_hint"

    # Student 3: similar_question
    monkeypatch.setattr(
        tutor,
        "CloudClient",
        lambda *a, **kw: _FakeCloudClient(
            lambda kwargs, n: kwargs["response_model"].model_validate(
                {
                    "prompt": "50 TL değerinde bir ürün önce %20 zamlanıp sonra yeni fiyatı üzerinden %20 indirilirse ne olur?",
                    "options": ["48 TL", "50 TL", "40 TL"],
                    "correct_index": 0,
                    "hint": "Ara tutarı bulduktan sonra indirimi yeni tutardan düşmeyi dene.",
                }
            )
        ),
    )
    res = client.post(R + "/ai-assist", headers=attempt_hdr, json={"action": "similar_question"})
    assert res.status_code == 200, res.text
    assert res.json()["question"]["correct_index"] == 0

    # Teacher actions: class_summary, next_lesson_plan, remedial_question
    for action in ("class_summary", "next_lesson_plan"):
        monkeypatch.setattr(
            tutor,
            "CloudClient",
            lambda *a, **kw: _FakeCloudClient(
                lambda kwargs, n: kwargs["response_model"].model_validate(
                    {"text": "Sınıfın anonim verilerine göre ara tutar kavramı tekrar edilmelidir."}
                )
            ),
        )
        res = client.post(
            R + "/ai-assist",
            headers=owner,
            json={"action": action, "room_code": code},
        )
        assert res.status_code == 200, res.text
        assert res.json()["action"] == action

    monkeypatch.setattr(
        tutor,
        "CloudClient",
        lambda *a, **kw: _FakeCloudClient(
            lambda kwargs, n: kwargs["response_model"].model_validate(
                {
                    "prompt": "80 TL olan bir defter önce %25 zamlanıp yeni fiyatından %25 indirim görürse son fiyat kaçtır?",
                    "options": ["75 TL", "80 TL", "60 TL"],
                    "correct_index": 0,
                    "hint": "Zamlı fiyatı bulduktan sonra yeni oran hesabını o değerden yap.",
                }
            )
        ),
    )
    res = client.post(
        R + "/ai-assist",
        headers=owner,
        json={"action": "remedial_question", "room_code": code},
    )
    assert res.status_code == 200, res.text
    assert res.json()["action"] == "remedial_question"
    assert res.json()["question"]["correct_index"] == 0
