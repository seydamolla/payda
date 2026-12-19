"""Projection of new findings for the mobile teacher review screen (talha d6644d2)."""


def mobile_finding(issue: dict, finding_id: str, item_ids: dict[tuple[str, str], str]) -> dict:
    """Use persistent IDs assigned by the backend for this specific revision."""
    variant = issue["variant_id"]
    family = issue["family_id"]
    row = dict(id=finding_id, code=issue["code"], message=issue["message"],
               severity={"BLOCKED":"blocking", "REVIEW":"warning"}[issue["severity"]],
               status="OPEN")
    if variant:
        row["variant_kind"] = {"standard":"standard", "guided":"supported"}[variant]
    if family:
        item_id = item_ids.get((variant, family))
        if not item_id:
            raise ValueError("Bu sürümde soru kimliği bulunamadı.")
        row["item_id"] = item_id
    return row
