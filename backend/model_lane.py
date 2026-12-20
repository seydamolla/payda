"""Bounded, process-local execution lane for the shared cloud services."""

import asyncio
import time
from collections import deque
from concurrent.futures import CancelledError, Future, wait
from dataclasses import dataclass, field
from threading import Condition, Event, Thread
from typing import Callable, Hashable

from fastapi import HTTPException


class LaneFull(HTTPException):
    def __init__(self):
        super().__init__(429, "Model kuyruğu dolu. Lütfen yeniden deneyin.")


def _timeout():
    return HTTPException(504, "Model yanıtı zamanında alınamadı. Lütfen yeniden deneyin.")


@dataclass(eq=False)
class _Job:
    key: Hashable | None
    fn: Callable
    future: Future = field(default_factory=Future)
    waiters: int = 1
    started: bool = False


def _observe_exception(future):
    # A timed-out or cancelled async caller may leave the shared work running.
    if not future.cancelled():
        future.exception()


class ModelLane:
    def __init__(self, capacity=32):
        self._capacity = capacity
        self._condition = Condition()
        self._pending = deque()
        self._active = None
        self._inflight = {}
        self._worker = None

    def _submit(self, key, fn):
        with self._condition:
            if key is not None and key in self._inflight:
                job = self._inflight[key]
                job.waiters += 1
                return job
            if len(self._pending) + int(self._active is not None) >= self._capacity:
                raise LaneFull()
            job = _Job(key, fn)
            self._pending.append(job)
            if key is not None:
                self._inflight[key] = job
            if self._worker is None:
                self._worker = Thread(target=self._work, name="payda-model", daemon=True)
                self._worker.start()
            self._condition.notify()
            return job

    def _release(self, job):
        with self._condition:
            job.waiters -= 1
            if not job.waiters and not job.started:
                self._pending.remove(job)
                if job.key is not None:
                    self._inflight.pop(job.key)
                job.future.cancel()

    def _work(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: bool(self._pending))
                job = self._pending.popleft()
                job.started = True
                self._active = job
            result = None
            error = None
            try:
                result = job.fn()
            except BaseException as exc:
                error = exc
            with self._condition:
                self._active = None
                if job.key is not None:
                    self._inflight.pop(job.key)
            if error is None:
                job.future.set_result(result)
            else:
                job.future.set_exception(error)
            del job, result, error

    def run(self, key, fn, timeout=360, *, cancel_event: Event | None = None):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError()
        job = self._submit(key, fn)
        try:
            if cancel_event is None:
                done, _ = wait([job.future], timeout=timeout)
                if not done:
                    raise _timeout()
            else:
                deadline = None if timeout is None else time.monotonic() + timeout
                while not job.future.done():
                    if cancel_event.is_set():
                        raise CancelledError()
                    remaining = None if deadline is None else deadline - time.monotonic()
                    if remaining is not None and remaining <= 0:
                        raise _timeout()
                    interval = 0.25 if remaining is None else min(remaining, 0.25)
                    wait([job.future], timeout=interval)
            return job.future.result()
        finally:
            self._release(job)

    async def arun(self, key, fn, timeout=360):
        job = self._submit(key, fn)
        try:
            future = asyncio.wrap_future(job.future)
            future.add_done_callback(_observe_exception)
            done, _ = await asyncio.wait([future], timeout=timeout)
            if not done:
                raise _timeout()
            return future.result()
        finally:
            self._release(job)


_lane = ModelLane()
run = _lane.run
arun = _lane.arun
