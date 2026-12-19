from copy import deepcopy
from uuid import uuid4
import pytest
from fastapi import HTTPException
from .test_review import draft, item, patch, approve, decide
from .test_jobs import PAIR
from backend import generation, planning, review


def test_other_block_number_not_allowed():
    task = dict(pedagogical_plan=dict(source_numbers=["32", "36"], protected_facts=[]))
    pair = dict(
        PAIR,
        evidence="32 kitap",
        standard="36 kitap kaç raf gerektirir?",
        supported="Düşün. 36 kitap kaç raf gerektirir?",
    )
    assert planning.check_draft(task, generation.Draft(pairs=[pair]))


def test_merge_keeps_external_finding(draft):
    _, _, r = draft
    fresh = deepcopy(r)
    item(fresh)["prompt"] = "İki görüş arasındaki fark nedir?"
    f = dict(
        id=str(uuid4()),
        item_id=item(r, 1)["id"],
        status="OPEN",
        severity="blocking",
        message="Birim yanlış",
        code="UNIT",
    )
    r["findings"].append(f)
    review.merge(
        {"current_revision": r},
        dict(variant_kind="standard", regenerate_item_id=item(r)["id"]),
        fresh,
    )
    assert f in r["findings"]


def test_sequence_leak():
    question = (
        "Kütüphane açıldı ve sonra yeni kitaplar geldi. Hangisi önce, hangisi sonra?"
    )
    plan = dict(
        learning_goal="Olayları tarih sırasına koymak", source_numbers=["1932", "1935"]
    )
    assert planning.check_pair(
        question, "Tarihleri bul. " + question, plan, "1932 açılış, 1935 kitaplar"
    )
    assert not planning.check_pair(
        "Hangisi önce, hangisi sonra?",
        "Tarihleri bul. Hangisi önce, hangisi sonra?",
        plan,
        "1932 açılış, 1935 kitaplar",
    )


@pytest.mark.parametrize(
    "text",
    ["Cevap 8. Sonuç kaçtır?", "Yanıt = 8. Sonuç kaçtır?", "Sonuç 8'dir. Sayı nedir?"],
)
def test_explicit_leaks(text):
    assert generation.prompt_error(text, "8")


def test_missing_family(draft):
    _, _, r = draft
    for v in r["variants"]:
        v["items"].clear()
    with pytest.raises(HTTPException) as exc:
        review.inspect({"sources": [], "question_count": 1}, r)
    assert exc.value.status_code == 409


def test_goal_change_does_not_silently_retarget_locked_items(draft):
    c, p, r = draft
    locked = patch(c, p, r, is_locked=True).json()
    assert (
        c.patch(
            p + "/revisions",
            json=dict(base_rev=locked["rev"], learning_goal="Yeni hedef"),
        ).status_code
        == 409
    )


def test_prompt_drift_requires_pair_review(draft):
    c, p, r = draft
    r = patch(c, p, r, prompt="İlk kütüphane ne zaman açıldı?").json()
    assert any(f["code"] == "ALIGNMENT" for f in r["findings"])
    assert decide(c, p, r).is_success
    assert approve(c, p).status_code == 409


def test_timeline_grounding():
    source = "Ada 2015 yılında okula başladı. Zeynep 2009 yılında doğdu."
    plan = {
        "learning_goal": "İki olayı tarih sırasına koymak",
        "source_numbers": ["2015", "2009"],
        "protected_facts": [],
    }
    task = dict(
        output_language="tr",
        question_count=1,
        pedagogical_plan=plan,
        blocks=[{"text": source}],
    )
    raw = {"pairs": [dict(
        block=1, evidence=source,
        standard="Ada 2015 yılında okula başladı. Zeynep 2009 yılında doğdu. Hangisi önce oldu?",
        supported="2015 ve 2009 yıllarını karşılaştır. Ada'nın okula başlaması mı Zeynep'in doğumu mu önce?",
        answer="Zeynep doğdu (2009), Ada okula başladı (2015)",
    )]}
    draft = generation.Draft.model_validate(generation.validate_pairs(raw))
    pair = draft.pairs[0]
    assert pair.model_dump() == raw["pairs"][0]
    assert pair.standard not in pair.supported and pair.answer not in pair.supported
    assert not planning.check_draft(task, draft)
    pair.answer = "2015 yılında başladı."
    assert planning.check_draft(task, draft)
    pair.answer = "2015, 2009"
    assert planning.check_draft(task, draft)
    pair.evidence = "Kaynaktan farklı bir alıntı"
    assert generation.check(draft, task["blocks"], 1)


@pytest.mark.parametrize(
    "s",
    [
        "2000 yılında açıldı. 2000 yılında kapandı.",
        "2015 yılında kuruldu. Sonra taşındı.",
        "2015 yılında 5 okul açıldı. 2018 yılında yenilendi.",
    ],
)
def test_ambiguous_dates_do_not_trigger_formatter(s):
    assert planning.dated_sentences(s) is None


def test_weak_guidance_requires_review(draft):
    c, p, r = draft
    payload = dict(
        base_rev=r["rev"],
        variant_kind="supported",
        item_id=item(r, 1)["id"],
        prompt="Nedeni düşünün. " + item(r)["prompt"],
    )
    r = c.patch(p + "/revisions", json=payload).json()
    assert r["findings"][1]["code"] == "ALIGNMENT"
    assert decide(c, p, r).is_success
    assert approve(c, p).status_code == 409
    r = c.get(p).json()["current_revision"]
    assert decide(c, p, r, 1).is_success
    assert approve(c, p).is_success


@pytest.mark.parametrize("stage", ["preview", "download"])
def test_revision_changes_during_render(draft, monkeypatch, stage):
    from backend import printing

    c, p, r = draft
    assert decide(c, p, r).is_success
    a = approve(c, p).json()
    body = dict(base_rev=a["rev"], kind="student_pdf", variant_kind="standard")
    url = c.post(p + "/exports", json=dict(body, preview_confirmed=True)).json()[
        "download_url"
    ]
    render = printing.render

    def concurrent_edit(*args):
        out = render(*args)
        assert patch(c, p, a["current_revision"], prompt="Hangi görüş?").is_success
        return out

    monkeypatch.setattr(printing, "render", concurrent_edit)
    response = (
        c.get(url) if stage == "download" else c.post(p + "/exports/preview", json=body)
    )
    assert response.status_code == 409
    assert not response.content.startswith(b"%PDF")
