"""Targeted AI repair request builder and strict patch applier."""

from copy import deepcopy
import re

from .numeric_checker import _tokens

_EDITABLE_ITEM_FIELDS = {"prompt", "skill", "hint", "kind"}
_EDITABLE_VARIANT_FIELDS = {"title", "subject", "instruction", "adapted_text"}
_FORBIDDEN_PATCH_FIELDS = {"status", "findings", "approved", "can_export", "rev", "job_id"}
_ALLOWED_PATCH_TOP = {"items", "teacher_keys", "variants"}

_REPAIR_RULES = [
    "Yalnızca targets ve teacher_keys içinde belirtilen hedef alanları düzelt.",
    "keep_unchanged listesindeki soru ve varyantlara dokunma.",
    "teacher_items listesindeki öğretmen korumalı öğeleri yeniden üretme.",
    "source_blocks dışındaki kaynak bilgisi veya yeni sayı ekleme.",
    "protected_values içindeki değerleri aynen koru; değiştirme veya yuvarlama.",
    "family_id, source_refs, rev, status, findings, approved ve can_export alanlarını değiştirme.",
    "Yalnızca istenen JSON yama yapısını döndür; açıklama veya ek alan ekleme.",
]


def _blocked_findings(result: dict) -> list[dict]:
    return [
        deepcopy(f)
        for f in result.get("findings", [])
        if isinstance(f, dict) and f.get("severity") == "BLOCKED"
    ]


def _variant_field_from_path(path: str) -> str | None:
    parts = path.split(".")
    if len(parts) == 3 and parts[0] == "variants" and parts[2] in _EDITABLE_VARIANT_FIELDS:
        return parts[2]
    return None


def _item_field_from_path(path: str) -> str | None:
    parts = path.split(".")
    if len(parts) >= 4 and parts[0] == "variants" and parts[2] == "items":
        field = parts[-1]
        if field in _EDITABLE_ITEM_FIELDS:
            return field
    return None


def _relevant_protected(
    protected: list[str],
    source_blocks: dict[str, str],
    findings: list[dict],
) -> list[str]:
    if not protected:
        return []
    combined_source = "\n".join(source_blocks.values())
    source_keys = {t.key for t in _tokens(combined_source)}
    finding_texts = [
        str(f.get(k, "") or "")
        for f in findings
        for k in ("source", "expected", "actual")
    ]
    finding_keys = {t.key for text in finding_texts for t in _tokens(text)}
    all_keys = source_keys | finding_keys
    combined_all = "\n".join([combined_source, *finding_texts])

    result: list[str] = []
    for value in protected:
        if not isinstance(value, str):
            continue
        val_keys = {t.key for t in _tokens(value)}
        if val_keys and (val_keys & all_keys):
            result.append(value)
        elif value.strip():
            pattern = re.compile(r"(?<!\w)" + re.escape(value.strip()) + r"(?!\w)")
            if pattern.search(combined_all):
                result.append(value)
    return result


def repair_request(
    result: dict,
    job: dict,
    context: dict,
    *,
    attempt: int = 0,
    protected_families: set[str] | frozenset[str] = frozenset(),
    max_attempts: int = 2,
) -> dict | None:
    """Build a minimal targeted regeneration package for BLOCKED findings."""
    blocked = _blocked_findings(result)
    if not blocked:
        return None

    if attempt >= max_attempts:
        return {
            "action": "teacher_edit",
            "attempt": attempt,
            "max_attempts": max_attempts,
            "export_locked": True,
            "reason": (
                f"En fazla {max_attempts} otomatik düzeltme denemesi tamamlandı; "
                "kalan engeller öğretmen düzenlemesi gerektiriyor."
            ),
            "findings": blocked,
        }

    variants_by_id: dict[str, dict] = {}
    items_by_pair: dict[tuple[str, str], dict] = {}
    refs_by_family: dict[str, list[str]] = {}
    for variant in job.get("variants", []):
        vid = variant.get("id", "")
        variants_by_id[vid] = variant
        for item in variant.get("items", []):
            fid = item.get("family_id", "")
            items_by_pair[(vid, fid)] = item
            existing = refs_by_family.setdefault(fid, [])
            for ref in item.get("source_refs", []):
                if ref not in existing:
                    existing.append(ref)

    item_targets_map: dict[tuple[str, str], dict] = {}
    variant_targets_map: dict[str, dict] = {}
    key_targets: dict[str, dict] = {}
    teacher_items: list[dict] = []
    targeted_refs: list[str] = []
    regenerable_findings: list[dict] = []

    def add_refs(refs: list[str]) -> None:
        for ref in refs:
            if ref and ref not in targeted_refs:
                targeted_refs.append(ref)

    def ensure_variant_target(vid: str, field: str, refs: list[str], finding: dict) -> None:
        entry = variant_targets_map.get(vid)
        if entry is None:
            entry = {
                "variant_id": vid,
                "fields": [],
                "current": {},
                "source_refs": [],
                "findings": [],
            }
            variant_targets_map[vid] = entry
        if field not in entry["fields"]:
            entry["fields"].append(field)
            variant = variants_by_id.get(vid, {})
            if field in variant:
                entry["current"][field] = variant[field]
        for ref in refs:
            if ref not in entry["source_refs"]:
                entry["source_refs"].append(ref)
        entry["findings"].append(finding)

    for finding in blocked:
        path = str(finding.get("path", "") or "")
        vid = str(finding.get("variant_id", "") or "")
        fid = str(finding.get("family_id", "") or "")
        f_refs = [r for r in finding.get("source_refs", []) if isinstance(r, str)]

        if path.startswith("teacher_keys."):
            key_fid = path.removeprefix("teacher_keys.").split(".")[0] or fid
            if key_fid in protected_families:
                teacher_items.append({
                    "kind": "teacher_key",
                    "family_id": key_fid,
                    "current_key": job.get("teacher_keys", {}).get(key_fid, ""),
                    "finding": finding,
                })
                continue
            key_refs = list(dict.fromkeys(f_refs or refs_by_family.get(key_fid, [])))
            add_refs(key_refs)
            regenerable_findings.append(finding)
            entry = key_targets.get(key_fid)
            if entry is None:
                entry = {
                    "current_key": job.get("teacher_keys", {}).get(key_fid, ""),
                    "source_refs": [],
                    "findings": [],
                }
                key_targets[key_fid] = entry
            for ref in key_refs:
                if ref not in entry["source_refs"]:
                    entry["source_refs"].append(ref)
            entry["findings"].append(finding)
            continue

        if fid and fid in protected_families:
            teacher_items.append({
                "kind": "item",
                "variant_id": vid,
                "family_id": fid,
                "current_item": deepcopy(items_by_pair.get((vid, fid))),
                "finding": finding,
            })
            continue

        v_field = _variant_field_from_path(path)
        i_field = _item_field_from_path(path)
        item = items_by_pair.get((vid, fid)) if fid else None
        item_refs = list(dict.fromkeys(
            (item.get("source_refs", []) if item else []) or f_refs
        ))
        if not item_refs and vid in variants_by_id:
            variant_refs = []
            for v_item in variants_by_id[vid].get("items", []):
                for ref in v_item.get("source_refs", []):
                    if ref not in variant_refs:
                        variant_refs.append(ref)
            item_refs = variant_refs

        add_refs(item_refs)
        regenerable_findings.append(finding)

        pair = (vid, fid)
        target = item_targets_map.get(pair)
        if target is None:
            target = {
                "variant_id": vid,
                "family_id": fid,
                "source_refs": [],
                "fields": [],
                "findings": [],
            }
            if item is not None:
                target["current_item"] = deepcopy(item)
            item_targets_map[pair] = target
        for ref in item_refs:
            if ref not in target["source_refs"]:
                target["source_refs"].append(ref)
        if i_field and i_field not in target["fields"]:
            target["fields"].append(i_field)
        if v_field:
            if v_field not in target["fields"]:
                target["fields"].append(v_field)
            variant = variants_by_id.get(vid, {})
            if v_field in variant:
                target.setdefault("current_variant_fields", {})[v_field] = variant[v_field]
            ensure_variant_target(vid, v_field, item_refs, finding)
        target["findings"].append(finding)

    if not item_targets_map and not key_targets and not variant_targets_map:
        return {
            "action": "teacher_edit",
            "attempt": attempt,
            "max_attempts": max_attempts,
            "export_locked": True,
            "reason": (
                "Kalan engeller korumalı soru ailelerine ait olduğu için "
                "otomatik düzeltme yapılamaz; öğretmen düzenlemesi gerekiyor."
            ),
            "findings": blocked,
            "teacher_items": teacher_items,
        }

    protected_item_pairs = {
        (ti.get("variant_id", ""), ti.get("family_id", ""))
        for ti in teacher_items
        if ti.get("kind") == "item"
    }
    keep_unchanged: list[dict] = []
    for variant in job.get("variants", []):
        vid = variant.get("id", "")
        for item in variant.get("items", []):
            pair = (vid, item.get("family_id", ""))
            if pair not in item_targets_map and pair not in protected_item_pairs:
                keep_unchanged.append({"variant_id": vid, "family_id": pair[1]})

    all_sources = context.get("sources", {})
    source_blocks = {
        sid: all_sources[sid]
        for sid in targeted_refs
        if sid in all_sources
    }
    protected_values = _relevant_protected(
        list(context.get("protected", [])),
        source_blocks,
        regenerable_findings,
    )

    return {
        "action": "regenerate",
        "job_id": job.get("job_id"),
        "rev": job.get("rev"),
        "attempt": attempt,
        "regeneration": attempt + 1,
        "max_attempts": max_attempts,
        "targets": list(item_targets_map.values()),
        "variant_targets": list(variant_targets_map.values()),
        "teacher_keys": key_targets,
        "keep_unchanged": keep_unchanged,
        "teacher_items": teacher_items,
        "source_blocks": source_blocks,
        "protected_values": protected_values,
        "rules": list(_REPAIR_RULES),
    }


def apply_repair(job: dict, patch: dict, request: dict) -> dict:
    """Apply a strictly scoped repair patch onto a deep copy of job."""
    if not isinstance(request, dict) or request.get("action") != "regenerate":
        raise ValueError("Bu istek otomatik düzeltme için uygun değil; öğretmen düzenlemesi gerekiyor.")
    if not isinstance(patch, dict):
        raise ValueError("Düzeltme yaması sözlük (dict) olmalıdır.")

    for key in patch:
        if key in _FORBIDDEN_PATCH_FIELDS:
            raise ValueError(f"Yamada yetki veya sürüm alanı kullanılamaz: {key}.")
        if key not in _ALLOWED_PATCH_TOP:
            raise ValueError(f"Yamada bilinmeyen alan var: {key}.")

    allowed_items = {
        (t.get("variant_id"), t.get("family_id"))
        for t in request.get("targets", [])
        if t.get("family_id")
    }
    allowed_keys = set(request.get("teacher_keys", {}).keys())
    allowed_variant_fields: dict[str, set[str]] = {}
    for vt in request.get("variant_targets", []):
        vid = vt.get("variant_id")
        if vid:
            allowed_variant_fields.setdefault(vid, set()).update(vt.get("fields", []))

    new_job = deepcopy(job)
    variants_by_id = {v.get("id"): v for v in new_job.get("variants", [])}

    if "items" in patch:
        items_patch = patch["items"]
        if not isinstance(items_patch, list):
            raise ValueError("Yama içindeki items alanı liste olmalıdır.")
        allowed_item_keys = {"variant_id", "family_id", "source_refs"} | _EDITABLE_ITEM_FIELDS
        for entry in items_patch:
            if not isinstance(entry, dict):
                raise ValueError("Her soru yaması sözlük (dict) olmalıdır.")
            for key in entry:
                if key in _FORBIDDEN_PATCH_FIELDS:
                    raise ValueError(f"Soru yamasında yetki veya sürüm alanı kullanılamaz: {key}.")
                if key not in allowed_item_keys:
                    raise ValueError(f"Soru yamasında bilinmeyen alan var: {key}.")
            vid = entry.get("variant_id")
            fid = entry.get("family_id")
            if (vid, fid) not in allowed_items:
                raise ValueError(f"Hedef dışı soru değiştirilemez: {vid}/{fid}.")
            variant = variants_by_id.get(vid)
            if variant is None:
                raise ValueError(f"Varyant bulunamadı: {vid}.")
            target_item = next(
                (it for it in variant.get("items", []) if it.get("family_id") == fid),
                None,
            )
            if target_item is None:
                raise ValueError(f"Soru ailesi bulunamadı: {vid}/{fid}.")
            if "source_refs" in entry and entry["source_refs"] != target_item.get("source_refs"):
                raise ValueError("source_refs alanı düzeltme yamasıyla değiştirilemez.")
            for field in _EDITABLE_ITEM_FIELDS:
                if field in entry:
                    target_item[field] = deepcopy(entry[field])

    if "teacher_keys" in patch:
        keys_patch = patch["teacher_keys"]
        if not isinstance(keys_patch, dict):
            raise ValueError("Yama içindeki teacher_keys alanı sözlük olmalıdır.")
        for fid, value in keys_patch.items():
            if fid in _FORBIDDEN_PATCH_FIELDS:
                raise ValueError(f"Öğretmen anahtarı yamasında yasaklı alan: {fid}.")
            if fid not in allowed_keys:
                raise ValueError(f"Hedef dışı öğretmen anahtarı değiştirilemez: {fid}.")
            if not isinstance(value, str):
                raise ValueError(f"Öğretmen anahtarı metin olmalıdır: {fid}.")
            new_job["teacher_keys"][fid] = value

    if "variants" in patch:
        variants_patch = patch["variants"]
        if not isinstance(variants_patch, list):
            raise ValueError("Yama içindeki variants alanı liste olmalıdır.")
        allowed_var_keys = {"id"} | _EDITABLE_VARIANT_FIELDS
        for entry in variants_patch:
            if not isinstance(entry, dict):
                raise ValueError("Her varyant yaması sözlük (dict) olmalıdır.")
            for key in entry:
                if key in _FORBIDDEN_PATCH_FIELDS:
                    raise ValueError(f"Varyant yamasında yetki veya sürüm alanı kullanılamaz: {key}.")
                if key not in allowed_var_keys:
                    raise ValueError(f"Varyant yamasında bilinmeyen alan var: {key}.")
            vid = entry.get("id")
            if vid not in allowed_variant_fields:
                raise ValueError(f"Hedef dışı varyant alanı değiştirilemez: {vid}.")
            variant = variants_by_id.get(vid)
            if variant is None:
                raise ValueError(f"Varyant bulunamadı: {vid}.")
            for field in entry:
                if field == "id":
                    continue
                if field not in allowed_variant_fields[vid]:
                    raise ValueError(f"Hedef dışı varyant alanı değiştirilemez: {vid}.{field}.")
                variant[field] = deepcopy(entry[field])

    return new_job
