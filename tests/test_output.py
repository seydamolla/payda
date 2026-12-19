from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase

from pypdf import PdfReader

from backend.output.answer_key import answer_key_pdf
from backend.output.board_generator import board_content
from backend.output.pdf_generator import worksheet_batch, worksheet_pdf


def activity(title="Öyküyü anlayalım", subject="Türkçe"):
    return SimpleNamespace(
        title=title,
        subject=subject,
        instruction="Metni dikkatle okuyunuz.",
        adapted_text="Çağrı, ışığı söndürdü. Güneş doğmuştu.",
        questions=[SimpleNamespace(
            id="PRIVATE-ID",
            prompt="Çağrı ne yaptı?",
            hint="İlk cümleye dön.",
            skill="PRIVATE-SKILL",
            source_id="PRIVATE-SOURCE",
        )],
        answers={"PRIVATE-ID": "PRIVATE-ANSWER ışığı söndürdü"},
    )


def pdf_pages(data):
    return PdfReader(BytesIO(data)).pages


class OutputTests(TestCase):
    def test_mixed_multipage_batch(self):
        a = activity()
        b = activity()
        b.questions = [SimpleNamespace(prompt=f"Adım {i} için gerekçeni yaz.", hint=None)
                       for i in range(1, 8)]
        pages = pdf_pages(worksheet_batch([(a, 18, False), (b, 6, True)]))
        texts = [p.extract_text() for p in pages]
        self.assertEqual(len(texts), 30)
        for index, text in enumerate(texts):
            self.assertIn("PAYDA", text)
            self.assertNotIn("PRIVATE-", text)
            self.assertEqual("Adım 1 " in text, index >= 18 and index % 2 == 0)
            self.assertEqual("Adım 7 " in text, index >= 18 and index % 2 == 1)
        self.assertIn("Ad soyad", texts[0])
        self.assertNotIn("Ad soyad", pdf_pages(answer_key_pdf(a))[0].extract_text())

    def test_preview_page_labels(self):
        a = activity()
        for data in (worksheet_pdf(a, preview=True), answer_key_pdf(a, preview=True)):
            self.assertIn("ONAYSIZ", pdf_pages(data)[0].extract_text())
        self.assertNotIn("ONAYSIZ", pdf_pages(worksheet_pdf(a))[0].extract_text())

    def test_student_pdf_contains_turkish_text_and_no_teacher_fields(self):
        pages = pdf_pages(worksheet_pdf(activity()))
        self.assertEqual(len(pages), 1)
        text = pages[0].extract_text()
        for value in ("Türkçe", "Öyküyü anlayalım", "Metni dikkatle okuyunuz.",
                      "Çağrı, ışığı söndürdü. Güneş doğmuştu.", "Çağrı ne yaptı?",
                      "İlk cümleye dön."):
            self.assertIn(value, text)
        self.assertNotIn("PRIVATE-", text)
        self.assertAlmostEqual(float(pages[0].mediabox.width), 595.28, places=1)
        self.assertAlmostEqual(float(pages[0].mediabox.height), 841.89, places=1)

    def test_ordered_batch_18_and_6_copies(self):
        batches = [(activity("Etkinlik A"), 18, False),
                   (activity("Etkinlik B"), 6, True)]
        pages = pdf_pages(worksheet_batch(batches))
        self.assertEqual(len(pages), 24)
        self.assertEqual(["Etkinlik A" in p.extract_text() for p in pages],
                         [True] * 18 + [False] * 6)
        self.assertEqual(["Etkinlik B" in p.extract_text() for p in pages],
                         [False] * 18 + [True] * 6)

    def test_board_contains_only_student_projection(self):
        self.assertEqual(board_content(activity()), {
            "title": "Öyküyü anlayalım",
            "subject": "Türkçe",
            "instruction": "Metni dikkatle okuyunuz.",
            "adapted_text": "Çağrı, ışığı söndürdü. Güneş doğmuştu.",
            "questions": [{"number": 1, "prompt": "Çağrı ne yaptı?", "hint": "İlk cümleye dön."}],
        })

    def test_student_projection_works_without_teacher_fields(self):
        item = activity()
        del item.answers
        for question in item.questions:
            del question.id, question.skill, question.source_id
        self.assertEqual(len(pdf_pages(worksheet_pdf(item))), 1)
        self.assertEqual(board_content(item)["questions"][0]["number"], 1)

    def test_teacher_key_contains_answers(self):
        text = pdf_pages(answer_key_pdf(activity()))[0].extract_text()
        self.assertIn("Öğretmen", text)
        self.assertIn("PRIVATE-ANSWER ışığı söndürdü", text)
        self.assertIn("Çağrı ne yaptı?", text)

    def test_literal_math_symbols_and_no_markup_interpretation(self):
        item = activity(subject="Matematik")
        item.questions[0].prompt = "3 < 5 & 9 − 2 > 3. <b>Gerekçe</b>"
        text = pdf_pages(worksheet_pdf(item))[0].extract_text()
        self.assertIn(item.questions[0].prompt, text)

    def test_answer_area_uses_math_grid_and_wide_prose_lines(self):
        def line_counts(item, wide):
            operations = pdf_pages(worksheet_pdf(item, wide=wide))[0].get_contents().operations
            horizontal = vertical = 0
            for (start, op), (end, next_op) in zip(operations, operations[1:]):
                if op == b"m" and next_op == b"l":
                    horizontal += start[1] == end[1]
                    vertical += start[0] == end[0]
            return horizontal, vertical

        compact, compact_vertical = line_counts(activity(), False)
        wide, wide_vertical = line_counts(activity(), True)
        math_horizontal, math_vertical = line_counts(activity(subject="MATEMATİK"), True)
        self.assertGreater(wide, compact)
        self.assertEqual(compact_vertical, 0)
        self.assertEqual(wide_vertical, 0)
        self.assertGreater(math_horizontal, 0)
        self.assertGreater(math_vertical, 0)

    def test_unsupported_character_is_not_silently_printed(self):
        item = activity()
        item.title = "Desteklenmeyen karakter \U0010FFFF"
        with self.assertRaises(ValueError):
            worksheet_pdf(item)

    def test_pagination_preserves_question_and_hint_as_a_group(self):
        item = activity()
        item.questions = [SimpleNamespace(
            prompt=f"Soru{i} " + "Cümleyi açıklayınız. " * 12,
            hint=f"İpucu{i}",
        ) for i in range(12)]
        pages = pdf_pages(worksheet_pdf(item))
        self.assertGreater(len(pages), 1)
        text_by_page = [page.extract_text() for page in pages]
        for i in range(12):
            matching = [text for text in text_by_page if f"Soru{i} " in text]
            self.assertEqual(len(matching), 1)
            self.assertIn(f"İpucu{i}", matching[0])

    def test_invalid_copy_count_fails(self):
        for copies in (0, -1, True, 1.5):
            with self.subTest(copies=copies), self.assertRaises(ValueError):
                worksheet_pdf(activity(), copies)

    def test_empty_batch_fails(self):
        with self.assertRaises(ValueError):
            worksheet_batch([])


def test_prompt_starting_with_matching_number_does_not_double_number():
    item = activity()
    item.questions = [SimpleNamespace(
        prompt="1. Her haftanın kitap sayısını yaz.\n2. Farkı açıkla.",
        hint=None,
    )]
    text = pdf_pages(worksheet_pdf(item))[0].extract_text()
    assert "1. 1." not in text
    assert "1. Her haftanın kitap sayısını yaz." in text
