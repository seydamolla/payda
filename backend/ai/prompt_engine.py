"""Dynamic prompt engineering and terminology/privacy guards for PAYDA V4.

Builds subject-, grade-, language-, and support-config-aware prompts for local
models while enforcing PAYDA's pedagogy and privacy rules:
- Never emit stigmatizing or misleading terms ("kolay", "BEP", ICD/F-codes, "%100 doğru").
- Never include or invent student names, diagnoses, or parent contact details.
- Output strictly valid JSON matching the target Pydantic schema.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .schemas import (
    ConceptExtractionResult,
    GenerationRequest,
    LLMVariantDraft,
    OutputLanguage,
    SourceBlockInput,
    VariantKind,
    VariantSupportConfig,
)

# Mirrors mobile/src/core/validation/terminologyGuard.ts
FORBIDDEN_TERM_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("kolay", re.compile(r"\bkolay\b", re.IGNORECASE)),
    ("BEP", re.compile(r"\bbep\b", re.IGNORECASE)),
    ("tanı kodu (ICD/F-kodu)", re.compile(r"\b[Ff]\d{2}(?:\.\d+)?\b")),
    ("yüzde yüz doğru", re.compile(r"yüzde\s*yüz\s*doğru|%100\s*doğru", re.IGNORECASE)),
)

_LANGUAGE_LABELS: dict[OutputLanguage, str] = {
    "tr": "Türkçe",
    "en": "İngilizce (English)",
    "de": "Almanca (Deutsch)",
    "fr": "Fransızca (Français)",
    "ar": "Arapça (العربية)",
}

_SUPPORT_INSTRUCTIONS: dict[str, str] = {
    "short_sentences": (
        "Her soruda ve yönergede kısa, sade ve tek yargılı cümleler kullan (tercihen 8-14 kelime)."
    ),
    "wide_spacing": (
        "Uzun paragraf bloklarından kaçın; madde işaretleri ve nefes alan kısa satırlar üret."
    ),
    "step_by_step": (
        "Her soru için `step_guides` alanını en az 2-3 numaralı işlem basamağıyla doldur "
        "(cevabı doğrudan vermek yerine çözüm yolunu göster)."
    ),
    "hints": (
        "Her soru için `hints` alanına cevabı açık etmeyen 1-2 yönlendirici kısa ipucu ekle."
    ),
    "glossary": (
        "Her soru için metindeki temel kavramları açıklayan en az 1 `glossary_terms` girdisi "
        "(`term`, `definition`) ekle."
    ),
    "second_language": (
        "Anahtar yönergeler için `second_language_note` alanında belirtilen ikinci dilde kısa "
        "yönerge özeti ver."
    ),
}


def find_forbidden_terms(text: str) -> list[str]:
    """Return labels of any forbidden terminology detected in text."""
    if not text or not text.strip():
        return []
    hits: list[str] = []
    for label, pattern in FORBIDDEN_TERM_RULES:
        if pattern.search(text):
            hits.append(label)
    return hits


def format_source_blocks(
    blocks: list[SourceBlockInput],
    max_chars_per_block: int = 1600,
    max_total_chars: int = 6000,
) -> str:
    """Serialize included source blocks with stable IDs for citation grounding."""
    lines: list[str] = []
    used_chars = 0
    for block in sorted(blocks, key=lambda b: b.order):
        if not block.included:
            continue
        cleaned = block.text.strip()[:max_chars_per_block]
        page_label = f" (sayfa {block.page_number})" if block.page_number else ""
        entry = f"[BLOCK id={block.id} source={block.source_id}{page_label}]\n{cleaned}"
        if used_chars + len(entry) > max_total_chars and lines:
            break
        lines.append(entry)
        used_chars += len(entry)
    return "\n\n".join(lines)


class PromptEngine:
    """Constructs system, task, and repair prompts dynamically."""

    def build_system_prompt(self, output_language: OutputLanguage = "tr") -> str:
        lang_name = _LANGUAGE_LABELS[output_language]
        return (
            "Sen PAYDA V4 için çalışan, öğretmenlere yardımcı yerel bir eğitim materyali "
            "tasarımcısısın.\n"
            f"- Çıktı dili: {lang_name}.\n"
            "- SADECE verilen kaynak bloklarına dayalı, pedagojik olarak uygun içerik üret.\n"
            "- ASLA öğrenci adı, tanı bilgisi, veli telefonu veya kişisel veri üretme/ekleme.\n"
            '- ASLA şu yasaklı/etiketleyici ifadeleri kullanma: "kolay", "BEP", ICD/F tanı kodları '
            '(ör. F90, F81), "yüzde yüz doğru", "%100 doğru".\n'
            "- Cevap anahtarı ve değerlendirme ölçütlerini (rubric) mutlaka doldur; "
            "öğrenciye yönelik soru metnine (`prompt`) cevabı yazma.\n"
            "- Yalnızca geçerli JSON döndür. Açıklama, giriş cümlesi veya markdown çiti ekleme."
        )

    def build_concept_extraction_prompt(
        self,
        *,
        subject: str,
        grade_level: int,
        output_language: OutputLanguage,
        blocks: list[SourceBlockInput],
    ) -> str:
        lang_name = _LANGUAGE_LABELS[output_language]
        formatted_blocks = format_source_blocks(blocks)
        schema_hint = json.dumps(
            ConceptExtractionResult.model_json_schema(),
            ensure_ascii=False,
        )
        return (
            f"Görev: Aşağıdaki kaynak metinleri analiz et.\n"
            f"Ders: {subject}\n"
            f"Sınıf Düzeyi: {grade_level}. Sınıf\n"
            f"Çıktı Dili: {lang_name}\n\n"
            "Beklenen çıktılar:\n"
            "1. `analysis`: Ders, tespit edilen ana konu, alt konular, zorluk düzeyi "
            "(foundational|intermediate|advanced), özet ve ön koşullar.\n"
            "2. `concepts`: Kaynakta geçen en önemli kavramlar (core/supporting), kısa tanımları "
            "ve ilgili `source_block_ids`.\n"
            "3. `suggested_learning_goals`: Ölçülebilir, Bloom taksonomisi düzeyli 2-4 öğrenme hedefi önerisi.\n\n"
            f"Kaynak Bloklar:\n{formatted_blocks}\n\n"
            f"JSON Şeması:\n{schema_hint}"
        )

    def _build_support_checklist(
        self,
        supports: VariantSupportConfig,
        second_language: OutputLanguage | None,
    ) -> str:
        active_lines: list[str] = []
        for field_name, instruction in _SUPPORT_INSTRUCTIONS.items():
            if getattr(supports, field_name):
                if field_name == "second_language":
                    sec_label = _LANGUAGE_LABELS.get(second_language or "en", "İngilizce")
                    active_lines.append(f"- {instruction} (İkinci dil: {sec_label})")
                else:
                    active_lines.append(f"- {instruction}")

        if not active_lines:
            return "- Standart sınıf düzeyi anlatım kullan; ekstra ipucu/adım zorunlu değildir."
        return "\n".join(active_lines)

    def build_variant_generation_prompt(
        self,
        *,
        request: GenerationRequest,
        variant_kind: VariantKind,
        concept_analysis: ConceptExtractionResult | None = None,
        question_count_override: int | None = None,
        locked_prompts: list[str] | None = None,
        repair_feedback: str | None = None,
    ) -> str:
        supports = request.support_preferences[variant_kind]
        lang_name = _LANGUAGE_LABELS[request.output_language]
        formatted_blocks = format_source_blocks(request.source_blocks)
        target_count = question_count_override or request.question_count
        variant_label = "Standart" if variant_kind == "standard" else "Destekli"

        concept_section = ""
        if concept_analysis is not None:
            terms = ", ".join(c.term for c in concept_analysis.concepts[:10] if c.source_block_ids)
            concept_section = (
                f"\nTespit Edilen Konu: {concept_analysis.analysis.detected_topic}\n"
                f"Öncelikli Kavramlar: {terms}\n"
            )

        locked_section = ""
        if locked_prompts:
            bullets = "\n".join(f"- {p[:200]}" for p in locked_prompts[:10])
            locked_section = (
                "\nKilitli (DEĞİŞTİRİLMEMESİ gereken) mevcut sorular — bunları tekrar etme, "
                f"tamamlayıcı yeni soru(lar) üret:\n{bullets}\n"
            )

        repair_section = ""
        if repair_feedback:
            repair_section = (
                "\nÖNCEKİ ÇIKTIDA HATA BULUNDU. Aşağıdaki sorunları düzelterek yeniden üret:\n"
                f"{repair_feedback}\n"
            )

        schema_hint = json.dumps(LLMVariantDraft.model_json_schema(), ensure_ascii=False)
        support_rules = self._build_support_checklist(supports, request.second_language)

        return (
            f"Görev: {request.subject} dersi, {request.grade_level}. sınıf için "
            f"'{variant_label}' ({variant_kind}) çalışma materyali ve soru seti üret.\n"
            f"Öğrenme Hedefi: {request.learning_goal}\n"
            f"Çıktı Dili: {lang_name}\n"
            f"Tahmini Süre: {request.estimated_minutes} dakika\n"
            f"Üretilecek Tam Soru Sayısı: {target_count}\n"
            f"{concept_section}"
            f"\nDestek ve Uyarlama Kuralları:\n{support_rules}\n"
            "\nSoru ve Cevap Anahtarı Kuralları:\n"
            "- Her sorunun `source_block_ids` alanına yalnız o soruyu doğrudan destekleyen onaylı blokları yaz. Her blok ayrı kontrol edilir.\n"
            "- `question_type`: multiple_choice, open_ended, short_answer veya step_problem.\n"
            "- Çoktan seçmeli sorularda 4 seçenek (`choices`) üret.\n"
            "- Her soru için `teacher_answer`, `explanation`, `total_points` ve en az 1 ölçüt içeren `rubric` "
            "(`criterion`, `points`, `expected_evidence`) zorunludur; ölçüt puanları toplamı `total_points` ile eşit olsun.\n"
            "- `material_intro`: Öğrencinin konuya hazırlanması için kısa, yaş düzeyine uygun giriş notu.\n"
            f"{locked_section}"
            f"{repair_section}\n"
            f"Kaynak Bloklar:\n{formatted_blocks}\n\n"
            f"JSON Şeması:\n{schema_hint}"
        )

    def build_repair_feedback(self, errors: list[str]) -> str:
        cleaned = [err.strip() for err in errors if err and err.strip()]
        if not cleaned:
            return "Önceki yanıt beklenen JSON şemasına uymadı."
        return "\n".join(f"- {item[:300]}" for item in cleaned[:8])

    @staticmethod
    def build_benchmark_cases() -> list[dict[str, Any]]:
        """Multi-subject Turkish test fixtures for model comparison."""
        return [
            {
                "case_id": "mat-5-kesirler",
                "subject": "Matematik",
                "grade_level": 5,
                "learning_goal": (
                    "Öğrenci paydaları eşit kesirlerle günlük yaşam problemlerini "
                    "modelleyerek çözer."
                ),
                "expected_keywords": ["kesir", "payda", "tepsi", "kalan"],
                "source_text": (
                    "Bir fırında sabah yapılan tepsinin 3/8'i öğlene kadar satılmıştır. "
                    "Öğleden sonra aynı tepsiden 2/8 daha satılmıştır. "
                    "Geriye tepsinin kaçta kaçı kalmıştır?"
                ),
            },
            {
                "case_id": "fen-6-hucre",
                "subject": "Fen Bilimleri",
                "grade_level": 6,
                "learning_goal": (
                    "Öğrenci bitki ve hayvan hücresi arasındaki temel yapı farklılıklarını karşılaştırır."
                ),
                "expected_keywords": ["hücre", "kloroplast", "duvar", "bitki"],
                "source_text": (
                    "Bitki hücrelerinde hücre zarının dışında selüloz yapılı hücre duvarı bulunur. "
                    "Kloroplast organeli fotosentez yaparak besin üretilmesini sağlar. "
                    "Hayvan hücrelerinde hücre duvarı ve kloroplast bulunmaz."
                ),
            },
            {
                "case_id": "tur-5-ana-fikir",
                "subject": "Türkçe",
                "grade_level": 5,
                "learning_goal": (
                    "Öğrenci okuduğu kısa bilgilendirici metnin ana fikrini ve yardımcı fikirlerini belirler."
                ),
                "expected_keywords": ["su", "tasarruf", "gelecek", "kaynak"],
                "source_text": (
                    "Tatlı su kaynakları yeryüzündeki toplam suyun çok küçük bir bölümünü oluşturur. "
                    "Muslukları gereksiz yere açık bırakmamak ve yağmur suyunu biriktirmek "
                    "gelecek nesiller için temiz suyun korunmasını sağlar."
                ),
            },
            {
                "case_id": "sos-7-iletisim",
                "subject": "Sosyal Bilgiler",
                "grade_level": 7,
                "learning_goal": (
                    "Öğrenci etkili iletişimde empati ve aktif dinlemenin rolünü örneklerle açıklar."
                ),
                "expected_keywords": ["empati", "dinleme", "iletişim", "anlayış"],
                "source_text": (
                    "Empati, kişinin kendisini karşısındakinin yerine koyarak onun duygularını "
                    "anlamaya çalışmasıdır. Göz teması kurmak ve söz kesmeden dinlemek "
                    "sağlıklı iletişimi güçlendirir."
                ),
            },
        ]
