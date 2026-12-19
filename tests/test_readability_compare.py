"""Tests for sentence_profile and compare_texts readability helpers."""

import unittest

from backend.quality.readability import analyze, compare_texts, sentence_profile
from backend.quality.validator import validate


class ReadabilityCompareTests(unittest.TestCase):
    def test_analyze_keys_unchanged(self):
        result = analyze("Ali eve gider. Ayşe kitap okur. Ali su içer ve güler.")
        self.assertEqual(
            set(result.keys()),
            {"words", "sentences", "avg_word_syllables", "avg_sentence_words", "score"},
        )

    def test_sentence_profile_fields_and_truncation(self):
        long_sent = " ".join(["kelime"] * 20) + "."
        text = f"Kısa cümle. {long_sent}"
        profile = sentence_profile(text)
        self.assertEqual(profile["words"], 22)
        self.assertEqual(profile["sentences"], 2)
        self.assertEqual(profile["max_sentence_words"], 20)
        self.assertEqual(profile["long_sentences"], 1)
        self.assertAlmostEqual(profile["avg_sentence_words"], 11.0, places=2)
        self.assertIsNotNone(profile["long_word_ratio"])
        self.assertIsNotNone(profile["avg_word_letters"])
        self.assertLessEqual(len(profile["longest_sentence"]), 200)

        very_long = "uzunkelime " * 30
        self.assertEqual(len(sentence_profile(very_long)["longest_sentence"]), 200)

    def test_sentence_profile_empty_text(self):
        profile = sentence_profile("")
        self.assertEqual(profile["words"], 0)
        self.assertEqual(profile["sentences"], 0)
        self.assertEqual(profile["max_sentence_words"], 0)
        self.assertEqual(profile["long_sentences"], 0)
        self.assertIsNone(profile["avg_sentence_words"])
        self.assertIsNone(profile["long_word_ratio"])
        self.assertIsNone(profile["avg_word_letters"])
        self.assertEqual(profile["longest_sentence"], "")

    def test_compare_texts_detects_simplification(self):
        source = (
            "Öğrenciler kütüphanedeki kaynaklardan yararlanarak araştırmalarını "
            "sürdürülebilirlik çerçevesinde ayrıntılı biçimde değerlendirdiler."
        )
        adapted = "Öğrenciler kütüphaneden kitap aldı. Araştırma yaptılar. Konuyu incelediler."
        comparison = compare_texts(source, adapted)
        self.assertEqual(set(comparison.keys()), {"source", "adapted", "delta", "simpler", "notes"})
        self.assertEqual(
            set(comparison["delta"].keys()),
            {"avg_sentence_words", "max_sentence_words", "long_word_ratio", "score"},
        )
        self.assertTrue(comparison["simpler"])
        self.assertTrue(comparison["notes"])
        self.assertLess(comparison["delta"]["avg_sentence_words"], 0)
        self.assertLess(comparison["delta"]["max_sentence_words"], 0)

    def test_compare_texts_same_text_is_none(self):
        text = "Ali eve gider. Ayşe kitap okur. Ali su içer ve güler."
        comparison = compare_texts(text, text)
        self.assertIsNone(comparison["simpler"])
        self.assertTrue(comparison["notes"])

    def test_validator_includes_comparison_in_metrics(self):
        ctx = {"sources": {"B1": "Okul kütüphanesinde 32 kitap var."}, "goal": "Bilgiyi bulma"}
        activity = {
            "title": "Kütüphane",
            "subject": "Türkçe",
            "instruction": "Metni oku.",
            "adapted_text": "Okul kütüphanesinde 32 kitap var.",
            "questions": [{"id": "q1", "source_id": "B1", "skill": "Bilgi", "prompt": "Kaç kitap?"}],
            "answers": {"q1": "32"},
        }
        report = validate(activity, ctx)
        self.assertIn("source", report.readability)
        self.assertIn("adapted", report.readability)
        self.assertIn("comparison", report.readability)


if __name__ == "__main__":
    unittest.main()
