"""Synthetic evaluation matrix for PAYDA quality validation (no teacher/model data)."""
from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path
from typing import Any

from backend.quality.validator import validate

ROOT = Path(__file__).parents[1]
DEFAULT_DATASET = ROOT / "examples" / "eval_v2.json"
DEFAULT_REPORT = ROOT / "docs" / "eval-report.md"


def _apply_mutation(activity: dict[str, Any], mut: dict[str, Any]) -> dict[str, Any]:
    """Return a deep-copied activity with a single mutation applied."""
    updated = copy.deepcopy(activity)
    field = mut["field"]
    before = mut["before"]
    after = mut["after"]
    target = mut.get("target")

    def replace_once(text: str, label: str) -> str:
        if before not in text:
            raise ValueError(f"Mutation 'before' not found in {label}: {before!r}")
        return text.replace(before, after, 1)

    if field == "adapted_text":
        updated["adapted_text"] = replace_once(updated["adapted_text"], "adapted_text")
    elif field == "instruction":
        updated["instruction"] = replace_once(updated["instruction"], "instruction")
    elif field == "prompt":
        question = _find_question(updated, target)
        question["prompt"] = replace_once(question["prompt"], f"questions.{question['id']}.prompt")
    elif field == "hint":
        question = _find_question(updated, target)
        if question.get("hint") is None:
            raise ValueError(f"Cannot mutate missing hint on {question['id']}")
        question["hint"] = replace_once(question["hint"], f"questions.{question['id']}.hint")
    elif field == "answer":
        qid = target or updated["questions"][0]["id"]
        if qid not in updated["answers"]:
            raise ValueError(f"Answer target {qid!r} not found")
        updated["answers"][qid] = replace_once(updated["answers"][qid], f"answers.{qid}")
    else:
        raise ValueError(f"Unknown mutation field: {field!r}")
    return updated


def _find_question(activity: dict[str, Any], target: str | None) -> dict[str, Any]:
    if not target:
        return activity["questions"][0]
    for q in activity["questions"]:
        if q["id"] == target:
            return q
    raise ValueError(f"Question target {target!r} not found")


def _context_for(source: dict[str, Any], variant_name: str) -> dict[str, Any]:
    supports = source.get("supports")
    if supports is None:
        supports = ["wide_spacing", "steps"] if variant_name == "guided" else ["wide_spacing"]
    elif isinstance(supports, dict):
        supports = supports.get(variant_name, [])
    return {
        "sources": source["sources"],
        "goal": source["goal"],
        "concepts": source.get("concepts", []),
        "protected": source.get("protected", []),
        "language": source.get("language", "tr"),
        "supports": supports,
    }


def _new_bucket() -> Counter:
    return Counter(
        clean_total=0,
        false_blocks=0,
        clean_review=0,
        mutations_total=0,
        caught_blocked=0,
        caught_review=0,
        missed=0,
        wrong_severity=0,
    )


def _finalize_bucket(bucket: Counter) -> dict[str, Any]:
    data = dict(bucket)
    data["false_accept_rate"] = (
        round(data["missed"] / data["mutations_total"], 4) if data["mutations_total"] else 0.0
    )
    data["false_reject_rate"] = (
        round(data["false_blocks"] / data["clean_total"], 4) if data["clean_total"] else 0.0
    )
    return data


def evaluate(path: Path | str = DEFAULT_DATASET) -> dict[str, Any]:
    """Run validate() on every clean variant and every mutation in eval_v2.json."""
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    summary = _new_bucket()
    by_subject: dict[str, Counter] = {}
    by_field: dict[str, Counter] = {}
    by_kind: dict[str, Counter] = {}
    by_variant: dict[str, Counter] = {}
    issues_list: list[dict[str, Any]] = []
    clean_reviews: list[dict[str, Any]] = []

    for source in records:
        sid = source["id"]
        subject = source["subject"]
        variants = source["variants"]
        clean_reports = {}

        for variant_name, activity in variants.items():
            ctx = _context_for(source, variant_name)
            report = validate(activity, ctx)
            clean_reports[variant_name] = (activity, ctx, report)
            is_false_block = int(report.status == "BLOCKED")
            is_clean_review = int(report.status == "REVIEW")

            for counter in (
                summary,
                by_subject.setdefault(subject, _new_bucket()),
                by_variant.setdefault(variant_name, _new_bucket()),
            ):
                counter["clean_total"] += 1
                counter["false_blocks"] += is_false_block
                counter["clean_review"] += is_clean_review

            if report.status != "READY":
                clean_reviews.append({
                    "id": sid,
                    "subject": subject,
                    "variant": variant_name,
                    "status": report.status,
                    "issues": [f"{i.severity}:{i.code}@{i.path}" for i in report.issues],
                })

        for mut in source["mutations"]:
            target_variants = [mut["variant"]] if mut.get("variant") else list(variants.keys())
            for variant_name in target_variants:
                activity, ctx, clean_report = clean_reports[variant_name]
                mutated = _apply_mutation(activity, mut)
                bad_report = validate(mutated, ctx)
                new_issues = [i for i in bad_report.issues if i not in clean_report.issues]
                is_missed = int(not new_issues)
                is_wrong_sev = int(bad_report.status != mut["expected"])
                is_caught_blocked = int(not is_missed and bad_report.status == "BLOCKED")
                is_caught_review = int(not is_missed and bad_report.status == "REVIEW")

                for counter in (
                    summary,
                    by_subject.setdefault(subject, _new_bucket()),
                    by_field.setdefault(mut["field"], _new_bucket()),
                    by_kind.setdefault(mut["kind"], _new_bucket()),
                    by_variant.setdefault(variant_name, _new_bucket()),
                ):
                    counter["mutations_total"] += 1
                    counter["caught_blocked"] += is_caught_blocked
                    counter["caught_review"] += is_caught_review
                    counter["missed"] += is_missed
                    counter["wrong_severity"] += is_wrong_sev

                if is_missed or is_wrong_sev:
                    issues_list.append({
                        "id": sid,
                        "subject": subject,
                        "variant": variant_name,
                        "field": mut["field"],
                        "kind": mut["kind"],
                        "expected": mut["expected"],
                        "actual": bad_report.status,
                        "before": mut["before"],
                        "after": mut["after"],
                    })

    result = _finalize_bucket(summary)
    result["dataset_path"] = str(Path(path))
    result["sources_total"] = len(records)
    result["mutation_defs_total"] = sum(len(s["mutations"]) for s in records)
    result["by_subject"] = {k: _finalize_bucket(v) for k, v in sorted(by_subject.items())}
    result["by_field"] = {k: _finalize_bucket(v) for k, v in sorted(by_field.items())}
    result["by_kind"] = {k: _finalize_bucket(v) for k, v in sorted(by_kind.items())}
    result["by_variant"] = {k: _finalize_bucket(v) for k, v in sorted(by_variant.items())}
    result["clean_reviews"] = clean_reviews
    result["issues_list"] = issues_list
    return result


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _breakdown_table(title: str, label: str, data: dict[str, dict[str, Any]]) -> str:
    lines = [
        f"### {title}",
        "",
        f"| {label} | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, row in data.items():
        lines.append(
            f"| {key} | {row['clean_total']} | {row['false_blocks']} | {row['clean_review']} "
            f"| {row['mutations_total']} | {row['caught_blocked']} | {row['caught_review']} "
            f"| {row['missed']} | {row['wrong_severity']} | {_pct(row['false_accept_rate'])} |"
        )
    return "\n".join(lines)


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# PAYDA Değerlendirme Raporu (`eval_v2`)",
        "",
        "> **Not:** Bu rapor tamamen ekip tarafından yazılmış **sentetik doğrulama verileri** kullanılarak oluşturulmuştur. "
        "Gerçek bir öğretmen pilotu veya gerçek model çıktısı **değildir**. Kişisel veri içermez.",
        "",
        "## Genel Özet",
        "",
        "| Metrik | Değer |",
        "|---|---:|",
        f"| Kaynak sayısı | {report['sources_total']} |",
        f"| Mutasyon tanımı sayısı | {report['mutation_defs_total']} |",
        f"| Temiz varyant değerlendirmesi | {report['clean_total']} |",
        f"| Hatalı engel (`false_blocks`) | {report['false_blocks']} |",
        f"| Temiz varyant öğretmen incelemesi (`clean_review`, hata değildir) | {report['clean_review']} |",
        f"| Toplam mutasyon değerlendirmesi | {report['mutations_total']} |",
        f"| Yakalanan — `BLOCKED` | {report['caught_blocked']} |",
        f"| Yakalanan — `REVIEW` | {report['caught_review']} |",
        f"| Kaçırılan (`missed`) | {report['missed']} |",
        f"| Yanlış önem derecesi (`wrong_severity`) | {report['wrong_severity']} |",
        f"| Yanlış kabul oranı (`false_accept_rate`) | {_pct(report['false_accept_rate'])} |",
        f"| Yanlış ret oranı (`false_reject_rate`) | {_pct(report['false_reject_rate'])} |",
        "",
        "## Kırılımlar",
        "",
        _breakdown_table("Ders Bazında", "Ders", report["by_subject"]),
        "",
        _breakdown_table("Alan Bazında", "Alan", report["by_field"]),
        "",
        _breakdown_table("Mutasyon Türü Bazında", "Tür", report["by_kind"]),
        "",
        _breakdown_table("Varyant Bazında", "Varyant", report["by_variant"]),
        "",
        "## Kaçırılan veya Yanlış Önem Dereceli Vakalar",
        "",
    ]
    if not report["issues_list"]:
        lines.append("Kaçırılan veya yanlış önem dereceli vaka yok.")
    else:
        lines.extend([
            "| Kaynak | Ders | Varyant | Alan | Tür | Beklenen | Gerçek | Önce | Sonra |",
            "|---|---|---|---|---|---|---|---|---|",
        ])
        for item in report["issues_list"]:
            lines.append(
                f"| `{item['id']}` | {item['subject']} | `{item['variant']}` | `{item['field']}` | `{item['kind']}` "
                f"| `{item['expected']}` | `{item['actual']}` | {item['before']} | {item['after']} |"
            )
    if report["clean_reviews"]:
        lines.extend([
            "",
            "## Temiz Varyantta Öğretmen İncelemesine (`REVIEW`) veya Engele Düşenler",
            "",
            "| Kaynak | Ders | Varyant | Durum | Bulgular |",
            "|---|---|---|---|---|",
        ])
        for item in report["clean_reviews"]:
            joined = ", ".join(item["issues"])
            lines.append(
                f"| `{item['id']}` | {item['subject']} | `{item['variant']}` | `{item['status']}` | {joined} |"
            )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    report = evaluate()
    DEFAULT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_REPORT.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
