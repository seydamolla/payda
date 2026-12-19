"""Offline layout sample with fictional classroom questions."""

from pathlib import Path
from backend.printing import render

questions = [
    (
        "Bir kitapçıda 48 defter 6 rafa eşit olarak yerleştiriliyor. Her rafta kaç defter olur?",
        "48 defteri 6 eşit gruba ayır. Bir grupta kaç defter var?",
        "48 ÷ 6 = 8. Her rafta 8 defter olur.",
    ),
    (
        "Bir sınıf 15 dakikada 12 fidan dikiyor. Aynı hızla 45 dakikada kaç fidan diker?",
        "Önce 45 dakikada kaç tane 15 dakika olduğunu bul. Her 15 dakikada 12 fidan dikilirse toplam kaç fidan dikilir?",
        "45 ÷ 15 = 3. Üç zaman aralığında 3 × 12 = 36 fidan dikilir.",
    ),
    (
        "Bir kütüphanede 5 kutunun her birinde 18 kitap var. Kitapların 27’si ödünç verildiğinde kaç kitap kalır?",
        "Önce 5 kutudaki toplam kitap sayısını bul. Her kutuda 18 kitap var. Toplamdan 27 kitabı çıkarırsan geriye kaç kitap kalır?",
        "5 × 18 = 90. Ödünç verilen 27 kitap çıkarılınca 63 kitap kalır.",
    ),
]


def main():
    variants = []
    for k, (kind, label) in enumerate(
        [("standard", "Standart"), ("supported", "Destekli")]
    ):
        variants.append(
            dict(
                kind=kind,
                label=label,
                supports={},
                items=[dict(prompt=q[k], teacher_answer=q[2]) for q in questions],
            )
        )
    p = dict(
        subject="Matematik",
        grade_level=5,
        estimated_minutes=15,
        rev=5,
        output_language="tr",
        current_revision=dict(variants=variants),
    )
    out = Path("output/pdf")
    out.mkdir(parents=True, exist_ok=True)
    for kind, v in [
        ("student_pdf", "standard"),
        ("student_pdf", "supported"),
        ("teacher_key", None),
        ("board", None),
    ]:
        data, n = render(p, kind, v)
        name = out / ("PAYDA-" + (v or kind) + ".pdf")
        name.write_bytes(data)
        print(name, n)


if __name__ == "__main__":
    main()
