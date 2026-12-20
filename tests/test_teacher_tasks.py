from unittest.mock import Mock
from sqlalchemy import create_engine, insert

from tests.test_unified_flow import R, _answer, _publish_room, c
from backend import tutor


def teacher(client, code, owner, action):
    return client.post(R + "/ai-assist", headers=owner, json=dict(room_code=code, action=action))


def join(client, code):
    return client.post(f"{R}/rooms/{code}/join").json()


def header(attempt):
    return {"X-Attempt": attempt["id"]}


def test_no_homework_without_evidence(c):
    client, _ = c
    code, owner, _ = _publish_room(client)
    join(client, code)
    assert teacher(client, code, owner, "personal_homework").status_code == 409
    assert teacher(client, code, {}, "reteach").status_code == 403


def test_same_room_identical_assists_share_validated_content(c, monkeypatch):
    client, _ = c
    code, _, _ = _publish_room(client)
    assist = Mock(return_value={"action": "extra_hint", "text": "Önce değişen tutarı bul."})
    monkeypatch.setattr(tutor, "assist", assist)
    for _ in range(30):
        response = client.post(R + "/ai-assist", headers=header(join(client, code)),
                               json={"action": "extra_hint"})
        assert response.status_code == 200
    assert assist.call_count == 1


def test_old_unreviewed_assist_cache_is_regenerated(c, monkeypatch):
    from backend import teacher_tasks
    client, db_path = c
    code, _, _ = _publish_room(client)
    student = join(client, code)
    old_key = teacher_tasks._key(["similar_question", {
        "beceri": student["skill"],
        "adim": "initial",
        "soru": student["question"]["prompt"],
        "secenekler": sorted(student["question"]["options"]),
    }])
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        with engine.begin() as conn:
            conn.execute(insert(teacher_tasks.pool).values(
                room=code, key=old_key, content={"action": "similar_question", "question": {"prompt": "Old"}},
            ))
        revised = {"action": "similar_question", "question": {"prompt": "Reviewed"}}
        monkeypatch.setattr(tutor, "assist", lambda *args, **kwargs: revised)
        response = client.post(R + "/ai-assist", headers=header(student), json={"action": "similar_question"})
        assert response.json() == revised
    finally:
        engine.dispose()


def test_old_unassigned_draft_cannot_be_sent_to_students(c):
    from backend import teacher_tasks
    client, db_path = c
    code, owner, _ = _publish_room(client)
    join(client, code)
    old_key = teacher_tasks._key(["reinforcement_test", "legacy"])
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        with engine.begin() as conn:
            conn.execute(insert(teacher_tasks.pool).values(
                room=code, key=old_key,
                content={"action": "reinforcement_test", "questions": [], "draft_id": old_key},
            ))
        response = client.post(R + "/assign", headers=owner, json={"room_code": code, "draft_id": old_key})
        assert response.status_code == 409
        assert "Yeniden" in response.json()["detail"]
    finally:
        engine.dispose()


def test_private_homework_and_adaptive_test(c, monkeypatch):
    from backend import teacher_content
    client, _ = c
    code, owner, _ = _publish_room(client)
    students = [join(client, code) for _ in range(3)]
    a, b, other = [header(st) for st in students]
    for student in students[:2]:
        for option in ("100 TL", "80 TL", "15 TL", "198 TL"):
            student = _answer(client, student, option)
    for option in ("96 TL", "198 TL"):
        students[2] = _answer(client, students[2], option)
    calls = []
    def question(context, *, focus, level, avoid):
        assert context["kaynak"] and context["beceri"]
        calls.append((focus, level))
        return dict(prompt=f"{len(calls)*100} TL tutarın yarısı kaç TL?",
                    options=[f"{len(calls)*50} TL", "3 TL", "7 TL"], correct_index=0, hint="İkiye böl.")
    monkeypatch.setattr(teacher_content, "question", question)
    monkeypatch.setattr(teacher_content, "reteach", lambda context: "Oranları yeni tutara uygula.")
    assert teacher(client, code, owner, "reteach").json()["text"].startswith("Oran")
    def items(h):
        return client.get(R + "/assignments", headers=h).json()["items"]
    def assign(action, count):
        draft = teacher(client, code, owner, action).json()
        data = dict(room_code=code, draft_id=draft["draft_id"])
        assert client.post(R + "/assign", headers={"X-Owner":"wrong"}, json=data).status_code == 403
        for _ in range(2):
            assert client.post(R + "/assign", headers=owner, json=data).json()["assigned"] == count
        return draft
    def answer(h, item, choice):
        return client.post(R + "/assignments/answer", headers=h, json=dict(id=item["id"], choice=choice))
    assert not items(a)
    draft = assign("personal_homework", 2)
    assert len(calls) == 1 and len(draft["questions"]) == 1
    assert not items(other)
    item, = items(a)
    assert "correct_index" not in item and "correct" not in item and "order" not in item
    assert items(a)[0]["options"] == item["options"]
    assert answer(b, item, 0).status_code == 404
    assert answer(a, item, item["options"].index("50 TL")).json()["correct"]
    assert answer(a, item, 1).status_code == 409
    report = client.get(f"{R}/rooms/{code}?include_insights=true", headers=owner).json()
    assert report["assignments"]["personal_homework"] == {
        "assigned": 2, "completed": 1, "answered": 1, "correct": 1
    }
    draft = assign("reinforcement_test", 3)
    assert len(draft["questions"]) == 3
    first, = items(other)
    assert first["level"] == "zor"
    assert not answer(other, first, first["options"].index("3 TL")).json()["correct"]
    assert items(other)[-1]["level"] == "orta"
    assert len(calls) == 4
    assert client.delete(f"{R}/rooms/{code}", headers=owner).is_success
    assert client.get(R + "/assignments", headers=a).status_code == 404


def test_level_uses_completed_work_even_when_assigned_early(c, monkeypatch):
    from backend import teacher_content
    client, _ = c
    code, owner, _ = _publish_room(client)
    student = join(client, code)
    def question(context, *, focus, level, avoid):
        return dict(prompt=f"{level} için yeni bir soru?", options=["A1", "B2", "C3"],
                    correct_index=0, hint="Yöntemi kontrol et.")
    monkeypatch.setattr(teacher_content, "question", question)
    draft = teacher(client, code, owner, "reinforcement_test").json()
    res = client.post(R + "/assign", headers=owner, json=dict(room_code=code, draft_id=draft["draft_id"]))
    assert res.json() == {"assigned": 1}
    assert client.get(R + "/assignments", headers=header(student)).status_code == 409
    for answer in ("96 TL", "198 TL"):
        student = _answer(client, student, answer)
    item, = client.get(R + "/assignments", headers=header(student)).json()["items"]
    assert item["level"] == "zor"
