import pytest
from .test_jobs import client, prepare, result, PAIR, BODY
from .test_review import draft, item, patch, decide, approve
from backend import planning


def test_preflight_and_pair(tmp_path):
    tasks = []

    async def model(task, feedback):
        tasks.append(task)
        return {"pairs": [PAIR]}

    with client(tmp_path, model) as c:
        p = prepare(c)
        bad = dict(BODY, plan={"protected_facts": ["Hariç."]})
        assert c.post(p + "/generate", json=bad).status_code == 422
        assert not tasks
        plan = dict(
            skill="Karşılaştırma", concepts=["Görüş"], protected_facts=["Bir görüş."]
        )
        j = c.post(p + "/generate", json=dict(BODY, plan=plan)).json()
        assert result(c, "/api/v1/jobs/" + j["job_id"])["status"] == "SUCCEEDED"
        r = c.get(p).json()["current_revision"]
        assert (
            r["pedagogical_plan"]
            == tasks[0]["pedagogical_plan"]
            == dict(plan, learning_goal=BODY["learning_goal"], source_numbers=[])
        )
        assert item(r)["family_id"] == item(r, 1)["family_id"]
        assert item(r)["id"] != item(r, 1)["id"]
        edited = c.patch(
            p + "/revisions",
            json=dict(base_rev=r["rev"], learning_goal="Çıkarım yapma"),
        ).json()
        assert edited["pedagogical_plan"]["learning_goal"] == "Çıkarım yapma"
        assert not edited["pedagogical_plan"].get("skill")


def test_lock_protects_answer(draft):
    c, p, r = draft
    r = patch(c, p, r, teacher_answer="Yeni örnek").json()
    assert item(r, 1)["teacher_answer"] == "Yeni örnek"
    r = patch(c, p, r, is_locked=True).json()
    change = dict(
        base_rev=r["rev"],
        variant_kind="supported",
        item_id=item(r, 1)["id"],
        teacher_answer="Başka",
    )
    assert c.patch(p + "/revisions", json=change).status_code == 409
    assert c.get(p).json()["rev"] == r["rev"]


def test_invalid_pair_blocks_approval(draft):
    c, p, r = draft
    r = patch(c, p, r, prompt="36 kitap kaç rafa dağılır?").json()
    assert any(
        f["code"] == "PAIR" and f["severity"] == "blocking" for f in r["findings"]
    )
    assert decide(c, p, r).is_success
    assert approve(c, p).status_code == 409


def test_single_change_keeps_fields(tmp_path):
    async def model(task, feedback):
        if "fixed_pair" not in task:
            return {"pairs": [PAIR]}
        assert task["fixed_pair"]["choices"] == ["A", "B"]
        if not feedback:
            return {"pairs": [dict(PAIR, answer="Değişti")]}
        return {"pairs": [dict(PAIR, standard="İki görüşü nasıl karşılaştırırsın?")]}

    with client(tmp_path, model) as c:
        p = prepare(c)
        j = c.post(p + "/generate", json=BODY).json()
        assert result(c, "/api/v1/jobs/" + j["job_id"])["status"] == "SUCCEEDED"
        r = patch(c, p, c.get(p).json()["current_revision"], choices=["A", "B"]).json()
        args = dict(
            BODY,
            base_rev=r["rev"],
            variant_kind="standard",
            regenerate_item_id=item(r)["id"],
        )
        j = c.post(p + "/generate", json=args).json()
        job = result(c, "/api/v1/jobs/" + j["job_id"])
        assert job["status"] == "SUCCEEDED" and job["attempts"] == 2
        new = c.get(p).json()["current_revision"]
        assert item(new) == dict(item(r), prompt="İki görüşü nasıl karşılaştırırsın?")
        assert item(new, 1) == item(r, 1)
        assert new["pedagogical_plan"] == r["pedagogical_plan"]


@pytest.mark.parametrize(
    "a,b",
    [
        ("32 kitap 4 rafa nasıl dağılır?", "36 kitap 4 rafa dağılırsa sonuç kaçtır?"),
        ("36 kitap 4 rafa nasıl dağılır?", "36 kitabı 4 rafa böl. Kaç tane düşer?"),
        ("Neden yürüdü?", "Yürüdü neden?"),
    ],
)
def test_bad_pairs(a, b):
    assert planning.check_pair(a, b, {"source_numbers": ["32", "4"]})


def test_guidance_preserves_core():
    from backend.generation import assemble

    raw = dict(PAIR, guidance="Önce ortak yönlerini düşün.")
    del raw["supported"]
    pair = assemble({"pairs": [raw]})["pairs"][0]
    assert pair["supported"] == raw["guidance"] + " " + pair["standard"]
    with pytest.raises(ValueError):
        assemble({"pairs": [dict(raw, guidance="Sonuç 8.")]})


def test_missing_protected_fact():
    from backend.generation import Draft

    task = {
        "pedagogical_plan": {
            "protected_facts": ["başka bir görüş"],
            "source_numbers": [],
        }
    }
    assert planning.check_draft(task, Draft(pairs=[PAIR]))


def test_multiple_families_and_legacy(draft):
    from copy import deepcopy

    _, _, rev = draft
    rev.pop("pedagogical_plan")
    for variant in rev["variants"]:
        first = variant["items"][0]
        first.pop("family_id")
        variant["items"].append(dict(deepcopy(first), order=1))
    rev["variants"][1]["items"].reverse()
    planning.ensure(rev)
    a, b = [v["items"] for v in rev["variants"]]
    assert a[0]["family_id"] == b[1]["family_id"] != a[1]["family_id"]
    assert not list(planning.pair_errors(rev))
    b.pop()
    assert list(planning.pair_errors(rev))


def test_chronology_single_date():
    plan = {
        "learning_goal": "İki olayı tarih sırasına koymak",
        "source_numbers": ["1932", "1935"],
    }
    assert planning.check_pair(
        "Olayların sırası nedir?",
        "Önce tarihleri karşılaştır. Olayların sırası nedir?",
        plan,
        "1932",
    )
