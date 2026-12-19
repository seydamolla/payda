import pytest
from backend.quality.adapter import validate_variants
from backend.quality.mobile import mobile_finding
from tests.test_v4_contract import JOB, CTX


def test_mobile_finding_contract():
    result = validate_variants(JOB | {"teacher_keys":{"q1":"14"}}, CTX)
    issue = next(f for f in result["findings"] if f["variant_id"] == "guided" and f["severity"] == "BLOCKED")
    mapping = {("guided","q1"):"item-42"}
    row = mobile_finding(issue, "db-24", mapping)
    assert row == dict(id="db-24", item_id="item-42", variant_kind="supported",
                       code=issue["code"], message=issue["message"], severity="blocking", status="OPEN")
    assert mobile_finding(issue | {"severity":"REVIEW"}, "db-25", mapping)["severity"] == "warning"
    with pytest.raises(ValueError):
        mobile_finding(issue, "db-24", {})
