"""Export a blinded teacher worksheet or import its completed labels."""
import argparse
import csv
import json
from pathlib import Path
from random import Random

from .hasan_eval import DEFAULT_DATASET, LABELS, _load_dataset


def worksheet():
    cases = list(_load_dataset(DEFAULT_DATASET))
    Random(20261220).shuffle(cases)
    return {
        f"P{i:03}": (case["id"], [case[k] for k in ("subject", "source_text", "left", "right")])
        for i, case in enumerate(cases, 1)
    }


def export(path):
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(["Kod", "Ders", "Kaynak", "Soru A", "Soru B", "Etiket"])
        for code, (_, texts) in worksheet().items():
            writer.writerow([code, *texts, ""])


def collect(path):
    remaining = worksheet()
    labels = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, delimiter=";")
        next(rows, None)
        for row in rows:
            if len(row) != 6 or row[0] not in remaining:
                raise ValueError(f"Geçersiz veya tekrarlanan satır {rows.line_num}")
            key, texts = remaining.pop(row[0])
            if row[1:5] != texts or row[5].strip() not in LABELS:
                raise ValueError(f"{row[0]} için metni veya etiketi kontrol edin")
            labels[key] = row[5].strip()
    if remaining:
        raise ValueError("Formda eksik satırlar var")
    return {"labels": labels}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("form", type=Path)
    parser.add_argument("--save-labels", type=Path)
    args = parser.parse_args()
    if args.save_labels:
        result = collect(args.form)
        with args.save_labels.open("x", encoding="utf-8") as output:
            json.dump(result, output, indent=2)
    else:
        export(args.form)
