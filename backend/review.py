"""Teacher decisions and approval belong to one project revision."""

from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import update, select
from . import database as db, generation, planning
from .quality.grounding import relevant


def items(rev):
    for variant in rev["variants"]:
        for item in variant["items"]:
            yield variant["kind"], item


def target(rev, kind, ident):
    for k, item in items(rev):
        if k == kind and item["id"] == str(ident):
            return item
    raise HTTPException(404, "Bu sürümde soru bulunamadı.")


def validate_target(project, data):
    ident, kind = data.get("regenerate_item_id"), data.get("variant_kind")
    rev = project.get("current_revision")
    if bool(ident) != bool(kind) or (ident and not rev):
        raise HTTPException(
            422, "Yenilemek için mevcut soruyu ve sürüm türünü birlikte seçin."
        )
    if ident:
        if data.get("plan") is not None:
            raise HTTPException(
                422, "Tek soruyu yenilerken plan göndermeyin. Mevcut plan korunur."
            )
        if target(rev, kind, ident)["is_locked"]:
            raise HTTPException(409, "Önce soru kilidini açın.")
        if any(project[k] != data[k] for k in ("learning_goal", "support_preferences")):
            raise HTTPException(
                422, "Tek soruyu yenilerken etkinlik ayarlarını koruyun."
            )
    elif rev and any(i["is_locked"] for _, i in items(rev)):
        raise HTTPException(409, "Toplu üretim öncesinde kilitleri açın.")


def merge(project, data, fresh):
    rev = project["current_revision"]
    kind = data["variant_kind"]
    old = target(rev, kind, data["regenerate_item_id"])
    new = next(i for k, i in items(fresh) if k == kind)
    if any(new["prompt"].casefold() == i["prompt"].casefold() for _, i in items(rev)):
        return None
    old["prompt"] = new["prompt"]
    rev.update({k: fresh[k] for k in ("rev", "updated_at")})
    rev["findings"] = [
        f for f in rev["findings"] if f["code"] != "CONTENT_REVIEW"
    ] + fresh["findings"]
    return rev


def valid_citations(item, blocks):
    refs = item["source_refs"]
    seen = set()
    for ref in refs:
        key = (ref["source_id"], ref["block_id"])
        excerpt = ref["excerpt"]
        if not excerpt or not excerpt.strip() or excerpt not in blocks.get(key, ""):
            return False
        if (key, excerpt.strip()) in seen:
            return False
        seen.add((key, excerpt.strip()))
        # Legacy single-source templates can have generic question stems.
        if len(refs) > 1 and not relevant(
            f"{item['prompt']} {item['teacher_answer']}", excerpt
        ):
            return False
    return bool(refs)


def inspect(project, rev, reset=False):
    planning.validate_structure(project, rev)
    refs = {
        (s["id"], b["id"]): b["text"]
        for s in project["sources"]
        for b in s["blocks"]
        if b["included"] and b["teacher_confirmed"]
    }
    warning = next((f for f in rev["findings"] if f["code"] == "CONTENT_REVIEW"), None)
    if warning is None:
        raise HTTPException(
            409, "Öğretmen inceleme kaydı eksik. Taslağı yeniden üretin."
        )
    if reset:
        warning = dict(
            id=str(uuid4()),
            code="CONTENT_REVIEW",
            severity="warning",
            status="OPEN",
            message=warning["message"],
        )
    findings = [warning] + [
        f
        for f in rev["findings"]
        if f["code"] not in {"CONTENT_REVIEW", "SOURCE", "PROMPT", "PAIR"}
    ]
    passed = 0
    for kind, item in items(rev):
        valid = valid_citations(item, refs)
        for code, error in [
            ("SOURCE", None if valid else "Kaynak alıntısı doğrulanamadı."),
            ("PROMPT", generation.prompt_error(item["prompt"], item["teacher_answer"])),
        ]:
            if error:
                findings.append(
                    dict(
                        id=str(uuid4()),
                        code=code,
                        message=error,
                        severity="blocking",
                        status="OPEN",
                        item_id=item["id"],
                        variant_kind=kind,
                    )
                )
            else:
                passed += 1
    for (kind, item), error in planning.pair_errors(rev):
        findings.append(
            dict(
                id=str(uuid4()),
                code="PAIR",
                message=error,
                severity="blocking",
                status="OPEN",
                item_id=item["id"],
                variant_kind=kind,
            )
        )
    pending = planning.alignment_warnings(rev)
    findings = [
        f
        for f in findings
        if f["code"] != "ALIGNMENT" or (not reset and f.get("item_id") in pending)
    ]
    for f in findings:
        if f["code"] == "ALIGNMENT":
            pending.pop(f["item_id"], None)
    for ident, message in pending.items():
        findings.append(
            dict(
                id=str(uuid4()),
                code="ALIGNMENT",
                severity="warning",
                status="OPEN",
                item_id=ident,
                variant_kind="supported",
                message=message,
            )
        )
    rev["findings"] = findings
    rev["checks"] = dict(
        passed_count=passed,
        failed_count=sum(
            f["severity"] == "blocking" and f["status"] == "OPEN" for f in findings
        ),
        pending_teacher_review_count=sum(
            f["severity"] != "blocking" and f["status"] == "OPEN" for f in findings
        ),
        last_run_at=db.now(),
    )


def edit(rev, body):
    changes = body.model_dump(
        exclude_none=True,
        exclude={"base_rev", "item_id", "variant_kind", "learning_goal"},
    )
    if changes or body.item_id or body.variant_kind:
        if not changes or not body.item_id or not body.variant_kind:
            raise HTTPException(422, "Soru, sürüm türü ve değişiklik gerekli.")
        item = target(rev, body.variant_kind, body.item_id)
        if item["is_locked"] and changes != {"is_locked": False}:
            raise HTTPException(409, "Önce soru kilidini açın.")
        opts = changes.get("choices")
        if opts and (
            len(opts) < 2
            or len(set(opts)) != len(opts)
            or any(not x or len(x) > 500 for x in opts)
        ):
            raise HTTPException(422, "En az iki farklı, boş olmayan seçenek girin.")
        if (
            "teacher_answer" in changes
            and changes["teacher_answer"] != item["teacher_answer"]
        ):
            for _, peer in items(rev):
                if peer["family_id"] == item["family_id"] and peer is not item:
                    if peer["is_locked"]:
                        raise HTTPException(
                            409,
                            "Ortak yanıtı değiştirmek için eş sorunun kilidini açın.",
                        )
                    peer["teacher_answer"] = changes["teacher_answer"]
        item.update(changes)
    elif not body.learning_goal:
        raise HTTPException(422, "Değişiklik belirtilmedi.")
    if body.learning_goal and body.learning_goal != rev["learning_goal"]:
        if any(i["is_locked"] for _, i in items(rev)):
            raise HTTPException(409, "Hedefi değiştirmeden önce soru kilitlerini açın.")
        rev["learning_goal"] = body.learning_goal
        rev["pedagogical_plan"]["learning_goal"] = body.learning_goal
        rev["pedagogical_plan"]["skill"] = None
    return bool(body.learning_goal or changes.keys() - {"is_locked"})


def apply(conn, pid, body, action, fid=None):
    conn.exec_driver_sql("BEGIN IMMEDIATE")
    project = db.get(conn, pid)
    if project["rev"] != body.base_rev:
        raise HTTPException(
            409, dict(current_rev=project["rev"], message="Güncel sürümü yeniden açın.")
        )
    if project["status"] not in ("IN_REVIEW", "APPROVED"):
        raise HTTPException(409, "İncelenecek etkinlik hazır değil.")
    fields = conn.scalar(
        select(db.Projects.metadata_fields).where(db.Projects.id == str(pid))
    )
    rev = fields["current_revision"]
    planning.ensure(rev)
    reset = action == "edit" and edit(rev, body)
    if action == "decide":
        finding = next((f for f in rev["findings"] if f["id"] == str(fid)), None)
        if not finding:
            raise HTTPException(404, "Bulgu bulunamadı.")
        if finding["severity"] == "blocking" or finding["status"] != "OPEN":
            raise HTTPException(
                409,
                "Yalnız açık uyarılar için karar verilebilir. Engelleyici hatayı soruda düzeltin.",
            )
        finding.update(
            status=body.status, review_rationale=body.rationale, reviewed_at=db.now()
        )
    inspect(project, rev, reset)
    if action == "approve" and any(f["status"] == "OPEN" for f in rev["findings"]):
        raise HTTPException(
            409, "Önce hataları düzeltin ve açık uyarıları gerekçeyle değerlendirin."
        )
    if project["status"] == "APPROVED" and action == "approve":
        return project
    if (
        action == "checks"
        and project["status"] == "APPROVED"
        and not any(f["status"] == "OPEN" for f in rev["findings"])
    ):
        return {k: rev[k] for k in ("checks", "rev", "findings")}
    stamp = db.now()
    rev.update(rev=body.base_rev + 1, updated_at=stamp)
    fields.update(learning_goal=rev["learning_goal"])
    fields.pop("approved_at", None)
    fields.pop("approved_rev", None)
    if action == "approve":
        fields.update(approved_at=stamp, approved_rev=rev["rev"])
    conn.execute(
        update(db.Projects)
        .where(db.Projects.id == str(pid))
        .values(metadata_fields=fields, rev=rev["rev"], updated_at=stamp)
    )
    if action == "approve":
        return db.get(conn, pid)
    if action == "checks":
        return {k: rev[k] for k in ("checks", "rev", "findings")}
    return finding if action == "decide" else rev
