"""Watching a long sizing from the page, and stopping it.

The split and thrust-to-weight search on simulated losses flies every split it tries; on a vehicle with strap-ons it ran
past 10 minutes (review/REVIEW_35.md N3, REVIEW_36.md case 78) behind a bare "sizing" with no way to stop it. The owner
accepts long sizings for such cases (2026-12-29), so there is no time limit: the page shows what is running and how
many sizings and flights it has done, and can stop it.

A run started by the page's Size button is watched by the thread that runs it (`watching`). Every sizing and every
flown ascent calls `tick`, which counts it and, once the page has asked to stop, raises `Stopped`. `Stopped` is a
BaseException, as KeyboardInterrupt is, so the `except Exception` of a search that tries split after split does not
take it for one split that failed; a run that is not watched (the command line, the tests) is never stopped.
"""
from __future__ import annotations

import threading

_T = threading.local()


class Stopped(BaseException):
    """The page asked for the sizing to stop."""


class watching:
    """`with watching(job):` - this thread's sizings and flights count into `job` and stop when `job["cancel"]` is set.
    `job` holds "cancel" (a threading.Event), "sizings", "flights" and "phase"."""

    def __init__(self, job):
        self.job = job

    def __enter__(self):
        self.prev = getattr(_T, "job", None)
        _T.job = self.job
        return self.job

    def __exit__(self, *exc):
        _T.job = self.prev
        return False


def tick(kind: str = "sizings") -> None:
    """One more sizing or flight (`kind` "sizings" or "flights"); raises Stopped once a stop is asked for."""
    job = getattr(_T, "job", None)
    if job is None:
        return
    job[kind] = job.get(kind, 0) + 1
    if job["cancel"].is_set():
        raise Stopped()


class held:
    """`with held(lock):` - take `lock`, waiting for it in short steps, and stop while waiting if the page asks: a sizing
    queued behind another stayed "running" for 208 s after it was stopped, until the one ahead of it ended
    (review/REVIEW_37.md J3). Unwatched, it simply waits."""

    def __init__(self, lock, step_s: float = 0.25):
        self.lock, self.step = lock, step_s

    def __enter__(self):
        job = getattr(_T, "job", None)
        if job is None:
            self.lock.acquire()
            return self
        while not self.lock.acquire(timeout=self.step):
            if job["cancel"].is_set():
                raise Stopped()
        return self

    def __exit__(self, *exc):
        self.lock.release()
        return False


def phase(text: str) -> None:
    """What the watched run is doing now, in words for the page."""
    job = getattr(_T, "job", None)
    if job is not None:
        job["phase"] = text
