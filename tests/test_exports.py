from io import BytesIO
from pypdf import PdfReader
import pytest
from .test_review import draft, patch, approve, decide
from backend.printing import render


@pytest.mark.parametrize(
    "kind,variant",
    [
        ("student_pdf", "standard"),
        ("student_pdf", "supported"),
        ("board", None),
        ("teacher_key", None),
    ],
)
def test_export(draft, kind, variant):
    c, p, r = draft
    url = p + "/exports"
    body = dict(kind=kind, variant_kind=variant, base_rev=r["rev"])
    assert c.post(url + "/preview", json=body).status_code == 409
    assert c.post(url, json=dict(body, preview_confirmed=True)).status_code == 409
    secret = "GİZLİANAHTAR845"
    r = patch(c, p, r, teacher_answer=secret, choices=["Kırmızı", "Yeşil"]).json()
    assert decide(c, p, r, reason="ÖZELGEREKÇE").is_success
    a = approve(c, p).json()
    body.update(base_rev=a["rev"])
    preview = c.post(url + "/preview", json=body)
    assert preview.status_code == 200, preview.text[:120]
    assert "inline" in preview.headers["content-disposition"]
    assert c.post(url, json=dict(body, preview_confirmed=False)).status_code == 422
    data = c.post(url, json=dict(body, preview_confirmed=True, copy_count=2))
    assert data.status_code == 201, data.text
    art = data.json()
    download = c.get(art["download_url"])
    assert download.content == preview.content
    assert "no-store" in download.headers["cache-control"]
    reader = PdfReader(BytesIO(download.content))
    assert len(reader.pages) == art["page_count"] and art["copy_count"] == 2
    text = " ".join(page.extract_text() for page in reader.pages)
    assert (secret in text) == (kind == "teacher_key")
    assert "ÖZELGEREKÇE" not in text and "Bir görüş." not in text
    assert ("Yeşil" in text) == (variant != "supported")
    assert ("Fikirleri yaz" in text) == (
        variant == "supported" or kind == "teacher_key"
    )
    assert patch(
        c, p, a["current_revision"], prompt="Başka hangi fikir var?"
    ).is_success
    assert c.get(art["download_url"]).status_code == 409
    assert c.delete(p).is_success
    assert c.get(art["download_url"]).status_code == 404


def test_bad_request(draft):
    c, p, r = draft
    for kind, variant, count in [
        ("student_pdf", None, 1),
        ("teacher_key", "standard", 1),
        ("board", None, 101),
        ("board", None, 0),
    ]:
        assert (
            c.post(
                p + "/exports",
                json=dict(
                    kind=kind,
                    variant_kind=variant,
                    copy_count=count,
                    preview_confirmed=True,
                    base_rev=r["rev"],
                ),
            ).status_code
            == 422
        )


def test_long_question(draft):
    c, p, r = draft
    project = c.get(p).json()
    i = project["current_revision"]["variants"][0]["items"][0]
    i["choices"] = ["W" * 490 + str(n) for n in range(12)]
    i["choices"][-1] += "SONŞIK"
    data, n = render(project, "student_pdf", "standard")
    reader = PdfReader(BytesIO(data))
    assert n > 1 and n == len(reader.pages)
    assert "SONŞIK" in reader.pages[-1].extract_text().replace("\n", "")
