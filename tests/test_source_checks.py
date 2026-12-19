"""Tests for source faithfulness, quotes, procedures, figure deps, omissions, and concepts."""

import json
import unittest
from pathlib import Path

from backend.quality.adapter import validate_variants
from backend.quality.concept_checker import extract_key_concepts
from backend.quality.models import Activity, Context
from backend.quality.source_checker import source_issues
from backend.quality.validator import validate


def _make(source, adapted=None, prompt="Metne göre yanıtlayın.", hint=None, protected=None, goal="Bilgiyi bulma"):
    ctx = Context.model_validate({
        "sources": {"B1": source},
        "goal": goal,
        "protected": protected or [],
    })
    item = Activity.model_validate({
        "title": "Etkinlik",
        "subject": "Genel",
        "instruction": "Soruyu yanıtlayın.",
        "adapted_text": source if adapted is None else adapted,
        "questions": [{"id": "q1", "source_id": "B1", "skill": goal, "prompt": prompt, "hint": hint}],
        "answers": {"q1": "Yanıt"},
    })
    return item, ctx


class QuoteMismatchTests(unittest.TestCase):
    def test_altered_quote_blocked_with_expected_source(self):
        src = "Atatürk eğitimde bilimin ve aklın önemini vurguladı."
        item, ctx = _make(src, adapted="Metinde “eğitimde paranın ve aklın önemini” denir.")
        issues = [i for i in source_issues(src, item, ctx) if i.code == "QUOTE_MISMATCH"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].severity, "BLOCKED")
        self.assertEqual(issues[0].expected, src)

    def test_exact_quote_normalized_whitespace_and_case_passes(self):
        src = "Su sıfır derecede donar ve yüz derecede kaynar."
        for adapted in [
            'Metinde "SU  sıfır derecede DONAR" yazar.',
            "Metinde «su sıfır derecede donar» yazar.",
            "Metinde ‘su sıfır derecede donar’ yazar.",
        ]:
            with self.subTest(adapted=adapted):
                item, ctx = _make(src, adapted=adapted)
                issues = [i for i in source_issues(src, item, ctx) if i.code == "QUOTE_MISMATCH"]
                self.assertEqual(issues, [])

    def test_short_or_question_quote_ignored(self):
        src = "Ali okula gitti."
        item, ctx = _make(src, prompt='“Kim anlatıyor?” ve “iki kelime” ifadelerini incele.')
        issues = [i for i in source_issues(src, item, ctx) if i.code == "QUOTE_MISMATCH"]
        self.assertEqual(issues, [])

    def test_creative_prompt_zero_overlap_quote_downgraded_to_review(self):
        src = "Su sıfır derecede donar."
        item, ctx = _make(src, prompt='Sence “gelecek için umutlu olalım” başlığı uygun mu?')
        issues = [i for i in source_issues(src, item, ctx) if i.code == "QUOTE_MISMATCH"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].severity, "REVIEW")


class ProcedureStepTests(unittest.TestCase):
    def test_added_safety_step_blocked_and_non_safety_review(self):
        src = "1. Parçayı masaya koy.\n2. Vidaları sık."
        bad_safety = "1. Parçayı masaya koy.\n2. Güvenlik eldiveni takıp sigortayı kapat.\n3. Vidaları sık."
        item, ctx = _make(src, adapted=bad_safety)
        added = [i for i in source_issues(src, item, ctx) if i.code == "PROCEDURE_STEP_ADDED"]
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0].severity, "BLOCKED")

        benign_added = "1. Parçayı masaya koy.\n2. Deftere tarih yaz.\n3. Vidaları sık."
        item2, ctx2 = _make(src, adapted=benign_added)
        added2 = [i for i in source_issues(src, item2, ctx2) if i.code == "PROCEDURE_STEP_ADDED"]
        self.assertEqual(len(added2), 1)
        self.assertEqual(added2[0].severity, "REVIEW")

    def test_missing_and_reordered_steps_review(self):
        src = "Adım 1: Kabloyu kontrol et.\nAdım 2: Soketi yerine tak.\nAdım 3: Cihazı çalıştır."
        missing = "1. Kabloyu kontrol et.\n2. Cihazı çalıştır."
        item, ctx = _make(src, adapted=missing)
        codes = {i.code: i.severity for i in source_issues(src, item, ctx)}
        self.assertEqual(codes.get("PROCEDURE_STEP_MISSING"), "REVIEW")

        reordered = "1. Soketi yerine tak.\n2. Kabloyu kontrol et.\n3. Cihazı çalıştır."
        item2, ctx2 = _make(src, adapted=reordered)
        codes2 = {i.code: i.severity for i in source_issues(src, item2, ctx2)}
        self.assertEqual(codes2.get("PROCEDURE_ORDER"), "REVIEW")

    def test_herkes_does_not_trigger_kes_safety_term(self):
        src = "1. Parçayı masaya koy.\n2. Vidaları sık."
        adapted = "1. Parçayı masaya koy.\n2. Herkes defterini açsın.\n3. Vidaları sık."
        item, ctx = _make(src, adapted=adapted)
        added = [i for i in source_issues(src, item, ctx) if i.code == "PROCEDURE_STEP_ADDED"]
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0].severity, "REVIEW")

    def test_matching_steps_in_order_clean(self):
        src = "1. Parçayı masaya koyun.\n2. Vidaları sıkın."
        adapted = "1. Parçayı masaya koy.\n2. Vidaları sık."
        item, ctx = _make(src, adapted=adapted)
        issues = [i for i in source_issues(src, item, ctx) if i.code.startswith("PROCEDURE_")]
        self.assertEqual(issues, [])


class FigureDependencyTests(unittest.TestCase):
    def test_explicit_external_visual_refs_trigger_review_once(self):
        cases = [
            ("Şekil 1 üzerinde akım yönünü incele.", "Şekil 1'de ne gösteriliyor?"),
            ("Aşağıdaki grafiğe bakarak yorum yap.", "Grafiği incele ve artış yılını yaz."),
            ("Verilen devre şeması üzerinden direnci hesapla.", "Direnci bulun."),
            ("Tablo 2 değerlerini karşılaştır.", "Haritayı incele ve başkenti bul."),
        ]
        for src, prompt in cases:
            with self.subTest(src=src):
                item, ctx = _make(src, prompt=prompt)
                issues = [i for i in source_issues(src, item, ctx) if i.code == "FIGURE_DEPENDENCY"]
                self.assertEqual(len(issues), 1)
                self.assertEqual(issues[0].severity, "REVIEW")

    def test_plain_text_description_does_not_trigger(self):
        src = "Resimde 4 ağaç var."
        item, ctx = _make(src, prompt="Kaç ağaç çizilmiş?")
        issues = [i for i in source_issues(src, item, ctx) if i.code == "FIGURE_DEPENDENCY"]
        self.assertEqual(issues, [])

    def test_question_only_adapter_catches_figure_dependency_and_quote(self):
        ctx = {"sources": {"B1": "Şekil 1 incelendiğinde artış görülür."}, "goal": "Bilgiyi bulma"}
        job = {
            "job_id": "j1",
            "rev": 1,
            "variants": [
                {"id": "standard", "items": [{"family_id": "q1", "source_refs": ["B1"], "prompt": 'Metinde “yanlış bir alıntı var” deniyor.'}]},
                {"id": "guided", "items": [{"family_id": "q1", "source_refs": ["B1"], "prompt": "Artışı yaz."}]},
            ],
            "teacher_keys": {"q1": "Artış"},
        }
        result = validate_variants(job, ctx)
        self.assertEqual(result["status"], "BLOCKED")
        codes = {f["code"] for f in result["findings"]}
        self.assertIn("QUOTE_MISMATCH", codes)
        self.assertIn("FIGURE_DEPENDENCY", codes)


class SourceOmissionAndConceptTests(unittest.TestCase):
    def test_omitted_sentence_with_number_or_concept_triggers_review(self):
        src = "Kütüphanede ilk hafta 32 kitap ödünç verildi. Okul bahçesine 45 yeni fidan dikildi."
        adapted = "Kütüphanede ilk hafta 32 kitap ödünç verildi."
        item, ctx = _make(src, adapted=adapted, protected=["32"])
        omissions = [i for i in source_issues(src, item, ctx) if i.code == "SOURCE_OMISSION"]
        self.assertTrue(omissions)
        self.assertTrue(all(i.severity == "REVIEW" for i in omissions))

    def test_source_limit_over_200_sentences(self):
        src = " ".join(f"Cümle {i} bilgi içerir." for i in range(205))
        item, ctx = _make(src, adapted="Kısa özet.")
        issues = [i for i in source_issues(src, item, ctx) if i.code == "SOURCE_LIMIT"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].severity, "REVIEW")

    def test_extract_key_concepts_merges_inflections(self):
        src = (
            "Fotosentez bitkilerde gerçekleşir. Fotosentezin temel ürünü besindir. "
            "Besin zinciri içinde enerji aktarılır. Besin zinciri ekosistemde önemlidir."
        )
        concepts = extract_key_concepts(src)
        self.assertTrue(any("fotosentez" in c for c in concepts))
        self.assertTrue(any("besin" in c for c in concepts))

    def test_key_concept_missing_in_validator_when_concepts_empty(self):
        src = (
            "Bitkilerde fotosentez süreci güneş ışığıyla başlar. "
            "Fotosentezin sonunda besin üretilir. "
            "Öğrenciler bu olayı defterine yazar."
        )
        ctx = {"sources": {"B1": src}, "goal": "Bilgiyi bulma"}
        activity = {
            "title": "Doğa",
            "subject": "Fen",
            "instruction": "Metni oku.",
            "adapted_text": "Öğrenciler bu olayı defterine yazar.",
            "questions": [{"id": "q1", "source_id": "B1", "skill": "Bilgi", "prompt": "Ne yazarlar?"}],
            "answers": {"q1": "Olayı"},
        }
        report = validate(activity, ctx)
        missing = [i for i in report.issues if i.code == "KEY_CONCEPT_MISSING"]
        self.assertTrue(missing)
        self.assertTrue(all(i.severity == "REVIEW" for i in missing))

    def test_library_sample_stays_ready(self):
        sample = json.loads((Path(__file__).parents[1] / "examples/library.json").read_text("utf8"))
        report = validate(sample["activity"], sample["context"])
        self.assertEqual(report.status, "READY", report.issues)


class SupportEnhancementTests(unittest.TestCase):
    def test_short_sentences_checks_instruction_and_prompt_imperatives(self):
        ctx = {"sources": {"B1": "Kısa metin. İki sayı var."}, "goal": "Bilgiyi bulma", "supports": ["short_sentences"]}
        activity = {
            "title": "Etkinlik",
            "subject": "Matematik",
            "instruction": "Sayıları yaz ve farkı bul.",
            "adapted_text": "Kısa metin. İki sayı var.",
            "questions": [{"id": "q1", "source_id": "B1", "skill": "Bilgi", "prompt": "Sayıları bul."}],
            "answers": {"q1": "2"},
        }
        report = validate(activity, ctx)
        self.assertTrue(any(i.code == "SUPPORT_SHORT_SENTENCES" and i.severity == "REVIEW" for i in report.issues))

    def test_steps_accepted_in_prompt_and_order_checked(self):
        ctx = {"sources": {"B1": "İlk hafta 10, ikinci hafta 20 kitap."}, "goal": "Karşılaştır", "supports": ["steps"]}
        ordered = {
            "title": "Etkinlik",
            "subject": "Matematik",
            "instruction": "Soruyu yanıtla.",
            "adapted_text": "İlk hafta 10, ikinci hafta 20 kitap.",
            "questions": [{
                "id": "q1",
                "source_id": "B1",
                "skill": "Karşılaştır",
                "prompt": "1. Sayıları yaz. 2. Farkı açıkla.",
            }],
            "answers": {"q1": "10"},
        }
        report_ok = validate(ordered, ctx)
        self.assertFalse(any(i.code in {"SUPPORT_STEPS", "SUPPORT_STEPS_ORDER"} for i in report_ok.issues))

        reversed_steps = ordered | {
            "questions": [{
                "id": "q1",
                "source_id": "B1",
                "skill": "Karşılaştır",
                "prompt": "1. Farkı açıkla. 2. Sayıları yaz.",
            }]
        }
        report_bad = validate(reversed_steps, ctx)
        self.assertTrue(any(i.code == "SUPPORT_STEPS_ORDER" and i.severity == "REVIEW" for i in report_bad.issues))


if __name__ == "__main__":
    unittest.main()
