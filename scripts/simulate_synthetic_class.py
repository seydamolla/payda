"""Synthetic randomized classroom simulator for PAYDA workshop testing.

Generates strictly labeled synthetic student answer paths against the
rule-based classroom API (`backend.learning`) using `tutor.example()`.
Never calls Ollama or any LLM, and never represents real student/teacher data.
"""

from __future__ import annotations

import argparse
import json
import random
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import tutor
from backend.main import create_app

SCRUBBED_STATE_KEYS = {"step", "scores", "route", "confidence", "tags", "listened"}
ARCHETYPES = (
    "reading_hurdle",
    "misconception_y1",
    "foundation_y2",
    "double_discount_y3",
    "unsure_correct",
    "mastered_direct",
)
ARCHETYPE_WEIGHTS = (4, 5, 3, 2, 2, 2)
OPTION_TAGS = {
    "initial": {"100 TL": "Y1", "80 TL": "Y2"},
    "plain": {"100 TL": "Y1", "80 TL": "Y2"},
    "probe": {"20 TL": "Y2", "15 TL": "Y3"},
    "transfer": {"200 TL": "Y1", "180 TL": "Y2"},
}


def _validate_local_base_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("base_url yalnızca yerel 127.0.0.1 veya localhost adresi olabilir.")
    return base_url.rstrip("/")


def _choose_plan(archetype: str, rng: random.Random) -> dict[str, dict[str, Any]]:
    def rand_listen(force: bool = False) -> bool:
        return True if force else rng.random() < 0.30

    if archetype == "reading_hurdle":
        initial_ans = rng.choice(["100 TL", "80 TL"])
        transfer_ans = "198 TL" if rng.random() < 0.85 else rng.choice(["200 TL", "180 TL"])
        return {
            "initial": {"answer": initial_ans, "confidence": rng.choice(["unsure", "guess"]), "listened": rand_listen(force=True)},
            "plain": {"answer": "96 TL", "confidence": rng.choice(["unsure", "sure"]), "listened": rand_listen()},
            "transfer": {"answer": transfer_ans, "confidence": rng.choice(["unsure", "sure"]), "listened": rand_listen()},
        }
    if archetype == "misconception_y1":
        transfer_ans = "198 TL" if rng.random() < 0.80 else "200 TL"
        return {
            "initial": {"answer": "100 TL", "confidence": "sure", "listened": rand_listen()},
            "plain": {"answer": "100 TL", "confidence": "sure", "listened": rand_listen()},
            "probe": {"answer": "30 TL", "confidence": rng.choice(["sure", "unsure"]), "listened": rand_listen()},
            "transfer": {"answer": transfer_ans, "confidence": rng.choice(["sure", "unsure"]), "listened": rand_listen()},
        }
    if archetype == "foundation_y2":
        transfer_ans = "198 TL" if rng.random() < 0.70 else "180 TL"
        return {
            "initial": {"answer": "80 TL", "confidence": rng.choice(["unsure", "sure"]), "listened": rand_listen()},
            "plain": {"answer": "80 TL", "confidence": rng.choice(["unsure", "sure"]), "listened": rand_listen()},
            "probe": {"answer": "20 TL", "confidence": rng.choice(["unsure", "guess"]), "listened": rand_listen()},
            "transfer": {"answer": transfer_ans, "confidence": rng.choice(["unsure", "guess"]), "listened": rand_listen()},
        }
    if archetype == "double_discount_y3":
        initial_ans = rng.choice(["100 TL", "80 TL"])
        plain_ans = rng.choice(["100 TL", "80 TL"])
        transfer_ans = "198 TL" if rng.random() < 0.65 else "180 TL"
        return {
            "initial": {"answer": initial_ans, "confidence": rng.choice(["unsure", "guess"]), "listened": rand_listen()},
            "plain": {"answer": plain_ans, "confidence": rng.choice(["unsure", "guess"]), "listened": rand_listen()},
            "probe": {"answer": "15 TL", "confidence": rng.choice(["unsure", "guess"]), "listened": rand_listen()},
            "transfer": {"answer": transfer_ans, "confidence": rng.choice(["unsure", "guess"]), "listened": rand_listen()},
        }
    if archetype == "unsure_correct":
        probe_ans = "30 TL" if rng.random() < 0.75 else "20 TL"
        return {
            "initial": {"answer": "96 TL", "confidence": rng.choice(["unsure", "guess"]), "listened": rand_listen()},
            "probe": {"answer": probe_ans, "confidence": rng.choice(["unsure", "sure"]), "listened": rand_listen()},
            "transfer": {"answer": "198 TL", "confidence": rng.choice(["unsure", "sure"]), "listened": rand_listen()},
        }
    return {
        "initial": {"answer": "96 TL", "confidence": "sure", "listened": rand_listen()},
        "transfer": {"answer": "198 TL", "confidence": "sure", "listened": rand_listen()},
    }


def _check_scrubbed_sqlite(db_path: Path, room_code: str) -> bool:
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT state FROM practice WHERE room = ?", (room_code,)
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        return False
    for (raw_state,) in rows:
        state = json.loads(raw_state)
        if set(state.keys()) != SCRUBBED_STATE_KEYS:
            return False
    return True


def _run_simulation(
    client: Any,
    students: int,
    seed: int | None,
    class_name: str,
    db_path: Path | None,
) -> dict[str, Any]:
    rng = random.Random(seed)
    if db_path is not None:
        lesson_payload = tutor.example().model_dump()
    else:
        ex_res = client.get("/api/v1/learn/example")
        ex_res.raise_for_status()
        lesson_payload = ex_res.json()

    pub_res = client.post(
        "/api/v1/learn/publish",
        json={"name": class_name, "lesson": lesson_payload, "approved": True},
    )
    pub_res.raise_for_status()
    room = pub_res.json()
    code, owner_key = room["code"], room["key"]

    if students >= len(ARCHETYPES):
        assigned = list(ARCHETYPES) + rng.choices(
            ARCHETYPES, weights=ARCHETYPE_WEIGHTS, k=students - len(ARCHETYPES)
        )
    else:
        assigned = rng.choices(ARCHETYPES, weights=ARCHETYPE_WEIGHTS, k=students)
    rng.shuffle(assigned)

    sessions: list[dict[str, Any]] = []
    expected_initial_tags: Counter[str] = Counter()
    expected_listened = 0

    for idx, archetype in enumerate(assigned, start=1):
        plan = _choose_plan(archetype, rng)
        join_res = client.post(f"/api/v1/learn/rooms/{code}/join")
        join_res.raise_for_status()
        current = join_res.json()
        attempt_id = current["id"]

        answers_taken: list[dict[str, Any]] = []
        tags_seen: dict[str, str] = {}
        route: str | None = None
        any_listened = False

        while current["step"] != "done":
            step = current["step"]
            spec = plan[step]
            options = current["question"]["options"]
            target_text = spec["answer"]
            choice_idx = options.index(target_text)
            listened = bool(spec["listened"])
            if listened:
                any_listened = True

            ans_res = client.post(
                "/api/v1/learn/answer",
                headers={"X-Attempt": attempt_id},
                json={
                    "step": step,
                    "choice": choice_idx,
                    "confidence": spec["confidence"],
                    "listened": listened,
                },
            )
            ans_res.raise_for_status()
            current = ans_res.json()
            feedback = current["feedback"]
            tag = OPTION_TAGS.get(step, {}).get(target_text)
            if not feedback["correct"] and tag:
                tags_seen[step] = tag
                if step == "initial":
                    expected_initial_tags[tag] += 1
            if feedback.get("route"):
                route = feedback["route"]
            answers_taken.append(
                {
                    "step": step,
                    "answer": target_text,
                    "confidence": spec["confidence"],
                    "correct": feedback["correct"],
                    "tag": tag if not feedback["correct"] else None,
                    "listened": listened,
                }
            )

        if any_listened:
            expected_listened += 1

        sessions.append(
            {
                "index": idx,
                "archetype": archetype,
                "route": route,
                "initial_tag": tags_seen.get("initial"),
                "tags": tags_seen,
                "listened": any_listened,
                "transfer_correct": bool(current["scores"]["transfer"]),
                "answers": answers_taken,
            }
        )

    rep_res = client.get(f"/api/v1/learn/rooms/{code}", headers={"X-Owner": owner_key})
    rep_res.raise_for_status()
    report = rep_res.json()

    scrubbed_valid = _check_scrubbed_sqlite(db_path, code) if db_path is not None else None
    return {
        "synthetic": True,
        "code": code,
        "seed": seed,
        "students": sessions,
        "report": report,
        "expected_initial_tags": dict(expected_initial_tags),
        "expected_listened": expected_listened,
        "scrubbed_states_valid": scrubbed_valid,
    }


def simulate_classroom(
    students: int = 20,
    seed: int | None = None,
    base_url: str | None = None,
    class_name: str = "8-A (Sentetik Simülasyon)",
) -> dict[str, Any]:
    """Run a randomized synthetic classroom simulation without calling any LLM."""
    if not 1 <= students <= 100:
        raise ValueError("students 1 ile 100 arasında olmalıdır.")

    if base_url is not None:
        clean_url = _validate_local_base_url(base_url)
        with httpx.Client(base_url=clean_url, trust_env=False, timeout=15.0) as client:
            return _run_simulation(client, students, seed, class_name, db_path=None)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        db_path = Path(tmp_dir) / "synthetic_sim.sqlite"
        app = create_app(db_path)
        with TestClient(app, base_url="http://localhost") as client:
            return _run_simulation(client, students, seed, class_name, db_path=db_path)


def _format_markdown(result: dict[str, Any]) -> str:
    report = result["report"]
    lines = [
        "[SENTETİK SİMÜLASYON — GERÇEK ÖĞRETMEN / ÖĞRENCİ VERİSİ DEĞİLDİR]",
        f"Sınıf kodu: `{result['code']}` | Tohum (seed): `{result['seed']}` | Öğrenci: `{len(result['students'])}`",
        "",
        "| # | Profil (Sentetik) | İlk Cevap | Etiket | Rota | Dinledi | Yeni Soru |",
        "|---:|---|---|---|---|---|---|",
    ]
    for s in result["students"]:
        first = s["answers"][0]
        first_str = f"{first['answer']} ({first['confidence']})"
        tag_str = s["initial_tag"] or "—"
        if s["tags"].get("probe"):
            tag_str = f"{tag_str} / probe:{s['tags']['probe']}"
        lines.append(
            f"| {s['index']} | {s['archetype']} | {first_str} | {tag_str} | "
            f"{s['route']} | {'Evet' if s['listened'] else 'Hayır'} | "
            f"{'Doğru' if s['transfer_correct'] else 'Yanlış'} |"
        )
    lines.extend(
        [
            "",
            "## Öğretmen Rapor Özeti (Sentetik)",
            f"- started: `{report['started']}` | completed: `{report['completed']}`",
            f"- initial doğru: `{report['initial']}` | transfer doğru: `{report['transfer']}` | confident_errors: `{report['confident_errors']}`",
            f"- routes: `{json.dumps(report['routes'], ensure_ascii=False, sort_keys=True)}`",
            f"- wrong_choices (initial): `{json.dumps(report.get('wrong_choices', []), ensure_ascii=False)}`",
            f"- listened: `{report.get('listened')}` | scrubbed_states_valid: `{result['scrubbed_states_valid']}`",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="PAYDA atölye sınıf raporu için sentetik öğrenci simülatörü (LLM çağırmaz)."
    )
    parser.add_argument("--students", type=int, default=20, help="Simüle edilecek öğrenci sayısı (1-100).")
    parser.add_argument("--seed", type=int, default=None, help="Tekrarlanabilir rastgelelik için tohum değeri.")
    parser.add_argument("--base-url", type=str, default=None, help="Yerel çalışan sunucu adresi (ör. http://127.0.0.1:8231).")
    parser.add_argument("--name", type=str, default="8-A (Sentetik Simülasyon)", help="Sınıf adı.")
    parser.add_argument("--json", action="store_true", help="Çıktıyı JSON olarak yazdır.")
    args = parser.parse_args(argv)

    result = simulate_classroom(
        students=args.students,
        seed=args.seed,
        base_url=args.base_url,
        class_name=args.name,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(_format_markdown(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
