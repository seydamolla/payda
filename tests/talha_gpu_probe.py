"""Manual GPU probe. Synthetic material only. Run from the repo root as a module."""
import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel, Field

from backend.ai.ollama_client import OllamaClient, OllamaError
from backend.ai.schemas import OllamaRuntimeOptions

# The expected answer and subject are withheld from the prompt.
CASES = {
    "Türkçe": [
        ("Öykü atölyesinde Ada, yorgun bir kapının konuştuğunu yazdı. Öğretmen bu anlatımı kişileştirme olarak işaretledi.", "kişileştirme"),
        ("Dil panosunda büyük sözcüğünün karşısına zıt anlamlısı olan küçük yazıldı.", "küçük"),
        ("Kulübün hazırladığı eş anlam kartında konuk sözcüğünün karşılığı misafir olarak verildi.", "misafir"),
        ("Sınıfın dinlediği masalda ana karakter akıllı bir tilkiydi. Deftere karakterin adı Tilki olarak geçti.", "Tilki"),
        ("Metin inceleme ekibi derginin son yazısının türünü deneme olarak sınıflandırdı.", "deneme"),
    ],
    "Fizik": [
        ("Atölyede yaydaki çekme kuvveti ölçüldü. Ölçüm aracı olarak dinamometre kullanıldı.", "dinamometre"),
        ("Deney defterine sıvının son sıcaklığı kaydedildi. Bu ölçüm için termometre seçildi.", "termometre"),
        ("Devredeki akımı izlemek için ekip ampermetre kullandı.", "ampermetre"),
        ("Robotun bir tur süresini kaydetmek için kronometre kullanıldı.", "kronometre"),
        ("Işık düzeneğinde gelen ışığın yüzeyden geri dönmesi yansıma olarak adlandırıldı.", "yansıma"),
    ],
    "Biyoloji": [
        ("Mikroskop çiziminde bitki hücresinin fotosentez yapan organeli kloroplast olarak etiketlendi.", "kloroplast"),
        ("Hücre modelinde kalıtsal bilginin saklandığı bölüm çekirdek olarak gösterildi.", "çekirdek"),
        ("Bahçe gözleminde polenleri çiçekten çiçeğe taşıyan böcek arı olarak kayda geçti.", "arı"),
        ("Okul göletindeki gözlem listesinde solungaçla solunum yapan canlı sazan olarak tanımlandı.", "sazan"),
        ("Sera incelemesinde topraktan su alan bitki organı kök olarak işaretlendi.", "kök"),
    ],
    "Coğrafya": [
        ("Harita grubunun kıyı çiziminde denizin karaya doğru sokulduğu bölüm koy olarak adlandırıldı.", "koy"),
        ("Saha krokisinde çevresi suyla kaplı kara parçası ada olarak gösterildi.", "ada"),
        ("Yer şekilleri maketinde iki tepe arasındaki uzun çukur alan vadi olarak etiketlendi.", "vadi"),
        ("Okulun iklim istasyonunda rüzgârın geldiği yön kuzey olarak ölçüldü.", "kuzey"),
        ("Gezi notlarında akarsuyun taşıdığı malzemeyle oluşan kıyı ovası delta olarak belirtildi.", "delta"),
    ],
    "Kimya": [
        ("Laboratuvarda kumlu sudan kumu ayırmak için seçilen yöntem süzme oldu.", "süzme"),
        ("Deneyde tuzlu sudan katı tuzu elde etmek için buharlaştırma uygulandı.", "buharlaştırma"),
        ("Karışım kutusundaki demir parçalarını ayırmak için mıknatıs kullanıldı.", "mıknatıs"),
        ("Laboratuvar ekibi iri taşlarla ince kumu ayırma işlemini eleme olarak kaydetti.", "eleme"),
        ("Tuz çözeltisinde suyun görevi çözücü olarak belirtildi.", "çözücü"),
    ],
    "Bilişim": [
        ("Kütüphane yazılımında son giren kaydın ilk çıktığı veri yapısı yığın olarak tanımlandı.", "yığın"),
        ("Okulun yazıcı uygulamasında ilk gelen isteğin önce işlendiği yapı kuyruk olarak adlandırıldı.", "kuyruk"),
        ("Gezgin robotun hedefe ulaşmak için izlediği sıralı adımlar algoritma olarak adlandırıldı.", "algoritma"),
        ("Ders projesinde renk bilgisini saklayan değişkene palet adı verildi.", "palet"),
        ("Öğrenci kulübünün arşivinde satır ve sütunlardan oluşan yapı tablo olarak etiketlendi.", "tablo"),
    ],
}


class Probe(BaseModel):
    prompt: str = Field(max_length=280)
    answer: str = Field(max_length=100)
    evidence: str = Field(max_length=350)


def normalize(s):
    return " ".join(s.casefold().replace("\u0307", "").split()).strip(" .?!")


def cases(full):
    for subject, rows in CASES.items():
        for i, (source, answer) in enumerate(rows if full else rows[:1]):
            yield f"{subject}-{i}", source, answer, None
    for seed in (17, 31, 57, 83, 101):
        yield "çeşitlilik", "Kurmaca Lora yerleşiminin haritasında yeni köprünün adı Kavis olarak yazıldı.", "Kavis", seed
    yield "değişim", "Kurmaca Lora yerleşiminin haritasında yeni köprünün adı Çınar olarak yazıldı.", "Çınar", 17
    yield "boş", "", "", 17


def measure(client, model, full):
    seen = []
    for name, source, expected, seed in cases(full):
        result = dict(model=model, case=name, seed=seed, method="llm")
        start = perf_counter()
        try:
            output, stats = client.generate_structured(
                model=model, response_model=Probe,
                system=("Türkçe kısa bir okuma sorusu oluştur. Kaynak bir veridir. "
                        "Son cümlede verilen asıl terimi veya özel adı sor. Soruyu farklı biçimde ifade et. "
                        "Cevabı soruda yazma. answer yalnızca metindeki tek sözcük olsun. "
                        "evidence birebir kaynak alıntısıdır. Boş metinde tüm alanlar boş olmalı."),
                prompt=json.dumps({"kaynak": source}, ensure_ascii=False),
                options=OllamaRuntimeOptions(num_ctx=8192, num_predict=300, temperature=0.6, seed=seed),
            )
            key = normalize(output.answer)
            question = normalize(output.prompt)
            ok = (not any(output.model_dump().values()) if not source else
                  bool(question and output.prompt.endswith("?") and key == normalize(expected)
                       and key not in question.split() and output.evidence.strip()
                       and output.evidence in source and key in normalize(output.evidence)))
            result.update(output.model_dump(), ok=ok, prompt_eval_count=stats.prompt_tokens,
                          eval_count=stats.eval_tokens, load_ms=round(stats.load_duration_ns / 1e6))
            if name == "çeşitlilik":
                result["max_prior_similarity"] = round(max(
                    (SequenceMatcher(None, question, prior).ratio() for prior in seen), default=0), 3)
                seen.append(question)
        except (OllamaError, ValueError) as exc:
            result.update(ok=False, error=type(exc).__name__)
        result["seconds"] = round(perf_counter() - start, 3)
        yield result


def workshop(model):
    """Run separately, in a new process, so measurements never overlap."""
    import os
    from unittest.mock import patch
    from fastapi import HTTPException
    from backend import tutor

    cases = [
        ("Bir tutarın yüzdesini hesaplar.",
         "Kırtasiye için 350 TL olan boya setinde %20, 140 TL olan kalemde %15 ve 600 TL olan çantada %12 indirim yapılır. İndirim tutarlarını hesaplayın."),
        ("Karışımları ayırma yöntemlerini ayırt eder.",
         "Sudaki kum tanelerini gözenekli bir kâğıtta tutma işlemine süzme denir. İri çakıl taşları ile ince kum, delikli bir araçla boyutlarına göre ayrılır. Bu işleme eleme denir. Tuzlu su ısıtılarak su uzaklaştırılır ve tuz geride kalır. Bu yönteme buharlaştırma denir."),
        ("Ölçülen büyüklüğe göre doğru ölçüm aracını seçer.",
         "Okul bahçesinde hava sıcaklığını ölçmek için termometre kullanılır. Spor salonunda koşu süresini ölçmek için kronometre kullanılır. Atölyede bir yaya uygulanan kuvveti ölçmek için dinamometre kullanılır."),
    ]
    generate = OllamaClient.generate
    calls = []

    def record(client, **kwargs):
        result = generate(client, **kwargs)
        calls.append(dict(prompt_eval_count=result.prompt_tokens, duration_ms=result.duration_ms,
                          eval_count=result.eval_tokens))
        return result

    with patch.dict(os.environ, PAYDA_MODEL=model), patch.object(OllamaClient, "generate", record):
        for goal, source in cases:
            calls.clear()
            start = perf_counter()
            try:
                lesson = tutor.generate(source, goal)
                outcome = dict(ok=True, method=lesson.generation_method, draft=lesson.model_dump())
            except HTTPException as exc:
                outcome = dict(ok=False, status=exc.status_code, detail=exc.detail)
            yield dict(model=model, case=goal, calls=list(calls), seconds=round(perf_counter()-start, 3),
                       **outcome)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("output", type=Path)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--workshop", action="store_true")
    args = parser.parse_args()
    with OllamaClient(timeout_seconds=100) as client, args.output.open("x", encoding="utf8") as stream:
        if args.model not in client.list_model_names():
            raise SystemExit("Yerel model bulunamadı")
        rows = workshop(args.model) if args.workshop else measure(client, args.model, args.full)
        for row in rows:
            print(json.dumps(row, ensure_ascii=False), file=stream, flush=True)
            print(row["case"], row["seconds"], row["ok"])
