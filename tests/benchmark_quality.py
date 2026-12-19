"""Reproducible local quality and PDF rendering micro-benchmark."""
import json
from io import BytesIO
import platform
import statistics
import time
from pathlib import Path
from types import SimpleNamespace

from pypdf import PdfReader

from backend.output.pdf_generator import worksheet_batch
from backend.quality.validator import validate
from tests.test_quality_dataset import evaluate


ROOT = Path(__file__).parents[1]
LOOPS = 7


def timed(operation, loops=LOOPS):
    samples = []
    result = None
    for _ in range(loops):
        start = time.perf_counter()
        result = operation()
        samples.append((time.perf_counter() - start) * 1000)
    ordered = sorted(samples)
    return result, {"median_ms": round(statistics.median(samples), 3),
                    "p95_ms": round(ordered[min(len(ordered) - 1, int(.95 * len(ordered)))], 3)}


def main():
    library = json.loads((ROOT / "examples/library.json").read_text("utf8"))
    activity, context = library["activity"], library["context"]
    dataset = json.loads((ROOT / "examples/quality_dataset.json").read_text("utf8"))
    bad_prompt = dict(activity)
    bad_prompt["questions"] = [dict(q) for q in activity["questions"]]
    bad_prompt["questions"][0]["prompt"] = bad_prompt["questions"][0]["prompt"].replace("45", "54")
    bad_key = dict(activity, answers={**activity["answers"], "q1": "14"})

    _, clean_t = timed(lambda: validate(activity, context))
    _, prompt_t = timed(lambda: validate(bad_prompt, context))
    _, key_t = timed(lambda: validate(bad_key, context))
    printable = SimpleNamespace(**activity)
    printable.questions = [SimpleNamespace(**q) for q in activity["questions"]]
    one_pdf, one_t = timed(lambda: worksheet_batch([(printable, 1, False)]))
    mixed_pdf, mixed_t = timed(lambda: worksheet_batch([(printable, 18, False), (printable, 6, True)]))

    print(json.dumps({
        "environment": {"python": platform.python_version(), "platform": platform.platform()},
        "loops_per_case": LOOPS,
        "quality_dataset": {"records": len(dataset), "metrics": evaluate()},
        "validation": {"clean": clean_t, "bad_prompt_45_to_54": prompt_t, "bad_key_14": key_t},
        "render": {"one_page": {**one_t, "actual_pages": len(PdfReader(BytesIO(one_pdf)).pages)},
                   "mixed_18_plus_6": {**mixed_t, "actual_pages": len(PdfReader(BytesIO(mixed_pdf)).pages)}},
    }, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
