"""Synthetic lesson for offline tests only."""
import json
from pathlib import Path

from backend.tutor import Lesson


def example():
    path = Path(__file__).resolve().parents[1] / "examples" / "percentage_misconceptions.json"
    return Lesson.model_validate(json.loads(path.read_text(encoding="utf-8"))["lesson"])
