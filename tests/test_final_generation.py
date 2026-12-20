"""Local, deterministic checks of the live generation boundary."""
from contextlib import nullcontext
from unittest.mock import Mock

from fastapi import HTTPException
import pytest

from tests.lesson_fixture import example
from backend import tutor, generation
from backend.ai import source_tools as st
from backend.ai.ollama_client import OllamaError
from backend.ai.prompt_engine import PromptEngine, format_source_blocks
from backend.ai.schemas import SourceBlockInput

MODEL = "qwen3-embedding:0.6b"


def test_missing_source_never_calls_model(monkeypatch):
    monkeypatch.setattr(tutor, "OllamaClient", lambda **kw: pytest.fail("model"))
    with pytest.raises(HTTPException) as e:
        tutor.generate("  ", "Soru üret")
    assert e.value.status_code == 422


def test_rank_tail_and_cache_without_clipping(monkeypatch):
    monkeypatch.setenv("PAYDA_EMBED_MODEL", MODEL)
    client = Mock()
    client.list_model_names.return_value = [MODEL]
    client.embed.side_effect = lambda model, texts: [
        [0, 2] if "kum" in s else [1, 0] for s in texts
    ]
    source = "Yazıda noktalama kullanılır. " * 200 + "İri kum elekle ayrılır."
    context = st.source_context(client, source, "kum")
    assert context["ilgili_bölümler"][0] == "İri kum elekle ayrılır."
    assert "B201" in context["seçilen"] and context["toplam_blok"] == 201
    assert len(context["kaynak"]) <= 4500
    st.source_context(client, source, "kum")
    assert client.embed.call_count == 1
    assert len(client.embed.call_args.args[1]) == 3
    client.list_model_names.return_value = []
    with pytest.raises(ValueError, match="embedding"):
        st.source_context(client, source, "kum")


def test_no_schema_duplication_or_cut(monkeypatch):
    text = "Ders metni. " * 180 + "En son cümle."
    block = SourceBlockInput(id="B", source_id="s", text=text)
    prompt = PromptEngine().build_concept_extraction_prompt(
        subject="Fen", grade_level=6, output_language="tr", blocks=[block])
    assert text in prompt and "$defs" not in prompt
    with pytest.raises(ValueError):
        format_source_blocks([block], max_total_chars=100)
    client = Mock()
    client.embed.side_effect = OllamaError("offline")
    assert st.source_context(client, text, "Konu", [MODEL])["kaynak"] == text


def test_changed_source_or_unrelated_quote_blocked():
    source = "Kuşlar göç eder. Suyun gaz hâline geçişine buharlaşma denir."
    blocks = st.split_source(source)
    q = tutor._EvidenceQuestion(evidence=blocks[1].text, prompt="Suyun gaz hâline geçişi nedir?",
        correct="Buharlaşma", wrong=["Donma", "Erime"], explanation="Sıvı gaz olur.")
    assert tutor._ground(q, blocks, source).source_refs[0].block_id == "B2"
    with pytest.raises(ValueError, match="evidence"):
        tutor._ground(q, blocks[:1], blocks[0].text)
    q.evidence = blocks[0].text
    with pytest.raises(ValueError):
        tutor._ground(q, blocks, source)


@pytest.mark.parametrize("duplicate", [False, True])
def test_model_supplies_prices_and_repairs_one_hint_with_evidence(monkeypatch, duplicate):
    source = "Boya 350 TL %20. Kalem 140 TL %15. Çanta 600 TL %12."
    client = Mock()
    monkeypatch.delenv("PAYDA_MODEL", raising=False)
    monkeypatch.setattr(tutor, "OllamaClient", lambda **kw: nullcontext(client))
    client.list_model_names.return_value = ["test"]
    def hint(name):
        return tutor._Hint(ad="Olası işlem hatası", note="Öğretmen açıklaması",
                           hint=name, follow_up="Hangi tutarı aldın?")
    hints = {n: [hint(f"{n} birinci yolunu incele"), hint(f"{n} ikinci yolunu incele")]
             for n in tutor._STEPS}
    hints["probe"][1].hint = hints["probe"][0].hint if duplicate else "Sonuç 72 TL"
    plan = tutor._Guidance(foundation="Yüz eş parçayı düşün.", strategy="Payı hesapla.",
                           reading="Oranı bul.", **hints)
    monkeypatch.setattr(tutor, "_recent_sets", [])
    prompts = ["350 TL’nin %20 oranındaki kısmı kaç TL?", "140 TL’nin %15 kadarı kaç TL?",
               "600 TL’nin %12 kadarı kaç TL?"]
    questions = tutor._Questions(**{
        name: dict(prompt=prompts[i], evidence=f"B{i+1}", correct=key,
                   wrong=["11 TL", "17 TL"], explanation=f"İstenen pay {key} bulunur.")
        for i, (name, key) in enumerate(zip(tutor._STEPS, ["70 TL", "21 TL", "72 TL"]))
    })
    plain = tutor._PlainPrompt(prompt="350 TL’nin %20 kadarı kaç TL?")
    client.generate_structured.side_effect = [(questions, None), (plain, None), (plan, None),
                                               (hint("Oranın tabanını kontrol et."), None)]
    lesson = tutor.generate(source, "Bir tutarın yüzdesini hesaplar.")
    assert lesson.generation_method == "llm"
    assert lesson.initial.wrong == ["11 TL", "17 TL"]
    assert lesson.initial.explanation == questions.initial.explanation
    calls = client.generate_structured.call_args_list
    assert calls[0].kwargs["response_model"] is tutor._Questions
    assert calls[2].kwargs["response_model"] is tutor._Guidance
    assert "Boya 350 TL" in calls[2].kwargs["prompt"]
    assert lesson.initial.source_refs == lesson.plain.source_refs
    assert lesson.transfer.source_refs[0].excerpt in source
    assert lesson.misconceptions["Y4"].hint == "Oranın tabanını kontrol et."
    assert lesson.misconceptions["Y1"].hint == hints["initial"][0].hint
    assert client.generate_structured.call_count == 4
    schema = client.generate_structured.call_args.kwargs["response_model"]
    if duplicate:
        assert schema.model_json_schema()["properties"]["hint"]["pattern"].startswith("^Hangi ")
    else:
        assert schema == tutor._Hint
    assert all(c.kwargs["options"].seed is None for c in client.generate_structured.call_args_list)


def test_web_does_not_allow_prefixed_support():
    pair = dict(block=1, evidence="Kıyı alanları", standard="Hangi alanlar?", answer="Kıyı",
                supported="Önce düşün. Hangi alanlar?")
    with pytest.raises(generation.GuidanceError):
        generation.validate_pairs({"pairs": [pair]})


def test_too_similar_questions_get_review_flag(monkeypatch):
    monkeypatch.setenv("PAYDA_EMBED_MODEL", MODEL)
    client = Mock()
    client.embed.return_value = [[1, 0], [0, 1], [1, 0]]
    notes = st.similar_pairs(client, [MODEL], dict(initial="Kuş", probe="Kum", transfer="Kuşlar"))
    assert len(notes) == 1 and "transfer" in notes[0]


def test_two_distinct_hints_and_private_teacher_notes():
    from backend import learning
    from sqlalchemy import create_engine, select
    from backend.database import Base
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    lesson = example()
    for tag, hint in zip(lesson.initial.wrong_tags, ["İşlem tabanına bak.", "Önce zammı bul."]):
        lesson.misconceptions[tag].hint = hint
    with engine.begin() as conn:
        for i, expected in enumerate(["İşlem tabanına bak.", "Önce zammı bul."]):
            session = learning.begin(conn, lesson)
            state = conn.scalar(select(learning.attempts.c.state).where(
                learning.attempts.c.id == learning.digest(session["id"])))
            for step, choice in (("initial", lesson.initial.wrong[i]), ("plain", lesson.plain.correct)):
                options = state["questions"][step]["public"]["options"]
                response = learning.advance(state, learning.Reply(
                    step=step, choice=options.index(choice), confidence="sure"))
            assert response["hint"] == expected
            assert all(m.note not in str(response) for m in lesson.misconceptions.values())


def test_only_invalid_sibling_is_generated_again():
    import json
    raw = {name: dict(prompt="Bu araç neyi ölçer?", correct="Kütle", wrong=["Boy", "Zaman"],
                      explanation="Terazi kullanılır.", evidence="Kütle ölçülür.") for name in tutor._STEPS}
    raw["probe"]["wrong"] = []
    repair = Mock(return_value=tutor._EvidenceQuestion(**raw["initial"]))
    with tutor.OllamaClient() as client:
        client._request = Mock(return_value={"response": json.dumps(raw)})
        result = tutor._structured_stage(client, "test", tutor._Questions, "", {}, 1200, repair)
    assert result.initial.model_dump() == raw["initial"]
    assert repair.call_count == 1 and repair.call_args.args[1] == "probe"


def test_no_student_hint_with_answer():
    lesson = example()
    lesson.misconceptions["Y1"].hint = "198 TL ile başla."
    with pytest.raises(HTTPException, match="İpucu"):
        tutor.check_lesson(lesson)
    tutor.check_lesson(lesson, discard_unsafe_hints=True)
    assert lesson.misconceptions["Y1"].hint is None


def test_unicode_second_question_cannot_bypass_single_question():
    pair = dict(block=1, evidence="Kıyı alanları", standard="Hangi alanlar?", answer="Kıyı",
                supported="Hangi yerler？ Neden seçildi?")
    with pytest.raises(generation.GuidanceError, match="tek soru"):
        generation.validate_pairs({"pairs": [pair]})


def test_reference_uses_real_sentence_not_first_characters():
    from backend.ai.content_generator import _excerpt
    item = Mock(prompt="Yay kuvveti hangi araçla ölçülür?", teacher_answer="Dinamometre")
    text = "Deniz kıyısı. " * 120 + "Yay kuvveti dinamometre ile ölçülür."
    quote = _excerpt(item, text)
    assert quote in text and "dinamometre" in quote and len(quote) <= 280


def test_block_id_resolution_does_not_accept_a_different_fact():
    source = "Tarlada elma yetişir. Kitapta iki harita bulunur."
    passages = st.split_source(source)
    item = tutor._EvidenceQuestion(evidence="B2", prompt="Kitapta kaç harita bulunur?",
                                  correct="İki", wrong=["Üç", "Beş"], explanation="İki harita var.")
    q = tutor._ground(item, passages, source)
    assert q.source_refs[0].excerpt == passages[1].text
    item.evidence = "B1"
    with pytest.raises(ValueError):
        tutor._ground(item, passages, source)
    item.evidence = "B3"
    with pytest.raises(ValueError):
        tutor._ground(item, passages, source)


def test_web_rank_keeps_original_numbers_and_protected_facts(monkeypatch):
    task = dict(blocks=[dict(block=1, text="Birinci"), dict(block=15, text="Son bölüm 64")],
                pedagogical_plan=dict(learning_goal="Sonuç", protected_facts=["64"]))
    monkeypatch.setattr(generation, "select_blocks", lambda client, source, goal: [source[-1]])
    assert generation._web_passages(task)["blocks"] == task["blocks"][1:]
    task["pedagogical_plan"]["protected_facts"] = ["Birinci"]
    with pytest.raises(generation.GuidanceError):
        generation._web_passages(task)


@pytest.mark.parametrize("text", ["Cihaz olmak?", "Ne olm?", "Bu %yüzdesi kaç?"])
def test_incomplete_live_questions(text):
    assert tutor._incomplete(text)


def test_plain_is_not_a_yes_no_question():
    with pytest.raises(ValueError, match="Evet"):
        tutor._check_plain(example().initial, tutor._PlainPrompt(prompt="Sıcaklık ölçen cihaz mı?"))


@pytest.mark.parametrize("source,goal", [
    ("Boya 350 TL %20. Kalem 140 TL %15. Çanta 600 TL %12.", "Bir tutarın yüzdesini hesaplar."),
    ("Su donar. Buz erir. Su buharlaşır.", "Hâl değişimlerini ayırt et."),
])
def test_no_template_when_generation_fails(monkeypatch, source, goal):
    client = Mock()
    client.list_model_names.return_value = ["test"]
    client.generate_structured.side_effect = OllamaError("offline")
    monkeypatch.delenv("PAYDA_MODEL", raising=False)
    monkeypatch.setattr(tutor, "OllamaClient", lambda **kw: nullcontext(client))
    with pytest.raises(HTTPException) as error:
        tutor.generate(source, goal)
    assert error.value.status_code == 503
    assert "hazır" not in error.value.detail
    assert client.generate_structured.call_args.kwargs["response_model"] is tutor._Questions
