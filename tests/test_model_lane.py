"""Offline concurrency tests for the local model execution lane."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi import HTTPException


def make_lane(capacity=32):
    from backend import model_lane

    return model_lane.ModelLane(capacity=capacity)


def test_thirty_distinct_requests_execute_in_fifo_order_on_one_worker():
    lane = make_lane()
    release = Event()
    started = Event()
    calls = []

    def generate(index):
        calls.append(index)
        if index == 0:
            started.set()
            assert release.wait(5)
        return index

    async def scenario():
        tasks = [asyncio.create_task(lane.arun(None, lambda i=i: generate(i))) for i in range(30)]
        try:
            assert await asyncio.to_thread(started.wait, 3)
            assert calls == [0]
        finally:
            release.set()
        assert await asyncio.gather(*tasks) == list(range(30))

    asyncio.run(scenario())
    assert calls == list(range(30))


def test_duplicate_requests_share_only_inflight_work():
    lane = make_lane(capacity=1)
    release = Event()
    started = Event()
    calls = []

    def generate():
        calls.append(1)
        started.set()
        assert release.wait(5)
        return len(calls)

    async def scenario():
        tasks = [asyncio.create_task(lane.arun("same", generate)) for _ in range(30)]
        try:
            assert await asyncio.to_thread(started.wait, 3)
            assert calls == [1]
            with pytest.raises(HTTPException) as overloaded:
                await lane.arun("different", generate)
            assert overloaded.value.status_code == 429
        finally:
            release.set()
        assert await asyncio.gather(*tasks) == [1] * 30

    asyncio.run(scenario())
    assert lane.run("same", generate) == 2


def test_timed_out_pending_work_is_removed_and_never_executed():
    lane = make_lane(capacity=2)
    release = Event()
    started = Event()
    calls = []

    def blocker():
        started.set()
        assert release.wait(5)

    with ThreadPoolExecutor(1) as executor:
        first = executor.submit(lane.run, None, blocker)
        try:
            assert started.wait(3)
            with pytest.raises(HTTPException) as timed_out:
                lane.run("pending", lambda: calls.append("abandoned"), timeout=0.02)
            assert timed_out.value.status_code == 504
            with pytest.raises(HTTPException) as timed_out:
                lane.run("replacement", lambda: calls.append("abandoned too"), timeout=0.02)
            assert timed_out.value.status_code == 504
        finally:
            release.set()
        first.result(timeout=3)
    assert lane.run("pending", lambda: "retried") == "retried"
    assert calls == []


def test_async_cancellation_does_not_cancel_another_waiter():
    lane = make_lane(capacity=2)
    release = Event()
    started = Event()
    calls = []

    def generate():
        calls.append("shared")
        started.set()
        assert release.wait(5)
        return 42

    async def scenario():
        first = asyncio.create_task(lane.arun("shared", generate))
        try:
            assert await asyncio.to_thread(started.wait, 3)
            second = asyncio.create_task(lane.arun("shared", generate))
            pending = asyncio.create_task(lane.arun("pending", lambda: calls.append("abandoned")))
            await asyncio.sleep(0)
            first.cancel()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            with pytest.raises(asyncio.CancelledError):
                await pending
        finally:
            release.set()
        assert await second == 42

    asyncio.run(scenario())
    assert lane.run(None, lambda: None) is None
    assert calls == ["shared"]


def test_failure_propagates_and_releases_key_for_retry():
    lane = make_lane()

    def broken():
        raise TimeoutError("model error")

    with pytest.raises(TimeoutError, match="model error"):
        lane.run("retry", broken)
    assert lane.run("retry", lambda: "recovered") == "recovered"


def test_workshop_topic_and_lesson_wait_for_shared_model(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from backend import model_lane, tutor
    from backend.main import create_app
    from tests.lesson_fixture import example

    lane = make_lane()
    monkeypatch.setattr(model_lane, "run", lane.run)
    release = Event()
    started = Event()
    synthesized = Event()
    calls = []

    def other_model_call():
        started.set()
        assert release.wait(5)

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def synthesize(*args):
        calls.append("topic")
        synthesized.set()
        return "Yüzde değişimleri yeni tutar üzerinden hesaplanır."

    def generate(source, goal, *, progress):
        calls.append("lesson")
        progress("QUESTION_GENERATION")
        lesson = example()
        lesson.generation_method = "llm"
        return lesson

    monkeypatch.setattr(tutor, "OllamaClient", FakeClient)
    monkeypatch.setattr(tutor, "_local_model", lambda client: "fake-model")
    monkeypatch.setattr(tutor, "synthesize_topic_source", synthesize)
    monkeypatch.setattr(tutor, "generate", generate)
    headers = {"X-Generation-Key": "a" * 32, "Idempotency-Key": "topic"}
    with TestClient(create_app(tmp_path / "lane.db"), base_url="http://localhost") as client:
        with ThreadPoolExecutor(1) as executor:
            active = executor.submit(lane.run, None, other_model_call)
            try:
                assert started.wait(3)
                res = client.post(
                    "/api/v1/learn/generations", headers=headers,
                    json={"goal": "Yüzde değişimleri", "topic": "Yüzde", "source_mode": "topic"},
                )
                assert res.status_code == 202
                url = res.headers["location"]
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    status = client.get(url, headers=headers).json()["status"]
                    if status != "QUEUED":
                        break
                    time.sleep(0.02)
                assert status == "RUNNING"
                assert not synthesized.wait(0.1)
            finally:
                release.set()
            active.result(timeout=3)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                status = client.get(url, headers=headers).json()["status"]
                if status in ("FAILED", "SUCCEEDED"):
                    break
                time.sleep(0.02)
            assert status == "SUCCEEDED"
    assert calls == ["topic", "lesson"]
