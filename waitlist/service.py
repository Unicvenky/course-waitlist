"""Enrollment, drop and FIFO waitlist promotion for ONE course offering.

Policy summary (see DESIGN.md for the full reasoning):

* Prerequisite rule: a learner is eligible iff their completed-course set
  contains EVERY prerequisite of the offering. No prerequisites => everyone
  registered is eligible.
* Ineligible at request time: rejected (INELIGIBLE). Never enrolled, never
  waitlisted.
* Ineligible at promotion time (e.g. a completion was revoked after they
  joined the waitlist): SKIPPED but RETAINED. They keep their queue position
  and are reconsidered on the next seat opening.
* All state mutations happen under one lock, so capacity and queue
  invariants hold under concurrent callers.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Iterable, List, Optional, Set


class EnrollStatus(str, Enum):
    ENROLLED = "ENROLLED"
    WAITLISTED = "WAITLISTED"
    ALREADY_ENROLLED = "ALREADY_ENROLLED"
    ALREADY_WAITLISTED = "ALREADY_WAITLISTED"
    INELIGIBLE = "INELIGIBLE"
    INVALID_LEARNER = "INVALID_LEARNER"


class DropStatus(str, Enum):
    DROPPED = "DROPPED"
    NOT_ENROLLED = "NOT_ENROLLED"
    INVALID_LEARNER = "INVALID_LEARNER"


@dataclass(frozen=True)
class EnrollResult:
    status: EnrollStatus
    message: str
    waitlist_position: Optional[int] = None  # 1-based, only for WAITLISTED / ALREADY_WAITLISTED


@dataclass(frozen=True)
class DropResult:
    status: DropStatus
    message: str
    promoted_learner_id: Optional[str] = None


class OfferingService:
    def __init__(self, capacity: int, prerequisites: Iterable[str] = ()):
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 0:
            raise ValueError("capacity must be a non-negative integer")
        self._capacity = capacity
        self._prerequisites: frozenset = frozenset(prerequisites)
        self._learners: Dict[str, Set[str]] = {}  # learner_id -> completed courses
        self._enrolled: Dict[str, None] = {}  # insertion-ordered set
        self._waitlist: Dict[str, None] = {}  # insertion order == FIFO order
        self._lock = threading.RLock()

    # ---- learner records (stand-in for the starter's learner data) ----

    def register_learner(self, learner_id: str, completed_courses: Iterable[str] = ()) -> None:
        self._require_valid_id(learner_id)
        with self._lock:
            self._learners[learner_id] = set(completed_courses)

    def set_completed_courses(self, learner_id: str, completed_courses: Iterable[str]) -> None:
        """Replace a learner's completed set (e.g. a grade correction). Does not
        evict an already-enrolled learner; it only affects future eligibility checks."""
        with self._lock:
            if learner_id not in self._learners:
                raise KeyError(learner_id)
            self._learners[learner_id] = set(completed_courses)

    # ---- public operations ----

    def enroll(self, learner_id: str) -> EnrollResult:
        if not self._valid_id(learner_id):
            return EnrollResult(EnrollStatus.INVALID_LEARNER, "learner id must be a non-empty string")
        with self._lock:
            if learner_id not in self._learners:
                return EnrollResult(EnrollStatus.INVALID_LEARNER, f"unknown learner {learner_id!r}")
            if learner_id in self._enrolled:
                return EnrollResult(EnrollStatus.ALREADY_ENROLLED, "learner is already enrolled")
            if learner_id in self._waitlist:
                return EnrollResult(
                    EnrollStatus.ALREADY_WAITLISTED,
                    "learner is already on the waitlist",
                    self._position(learner_id),
                )
            if not self._eligible(learner_id):
                return EnrollResult(EnrollStatus.INELIGIBLE, "prerequisites not satisfied")
            if len(self._enrolled) < self._capacity:
                self._enrolled[learner_id] = None
                return EnrollResult(EnrollStatus.ENROLLED, "enrolled")
            self._waitlist[learner_id] = None
            return EnrollResult(
                EnrollStatus.WAITLISTED, "course full; added to waitlist", self._position(learner_id)
            )

    def drop(self, learner_id: str) -> DropResult:
        if not self._valid_id(learner_id):
            return DropResult(DropStatus.INVALID_LEARNER, "learner id must be a non-empty string")
        with self._lock:
            if learner_id not in self._enrolled:
                # Covers repeated drops, never-enrolled, unknown, and waitlisted-only learners.
                return DropResult(DropStatus.NOT_ENROLLED, "learner is not enrolled")
            del self._enrolled[learner_id]
            promoted = self._promote_one()
            return DropResult(DropStatus.DROPPED, "dropped", promoted)

    # ---- read-only views ----

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "capacity": self._capacity,
                "enrolled": list(self._enrolled),
                "waitlist": list(self._waitlist),
            }

    def check_invariants(self) -> None:
        """Raise AssertionError if any documented invariant is violated."""
        with self._lock:
            assert len(self._enrolled) <= self._capacity, "over capacity"
            assert not (set(self._enrolled) & set(self._waitlist)), "learner both enrolled and waitlisted"
            if len(self._enrolled) < self._capacity:
                assert not any(
                    self._eligible(l) for l in self._waitlist
                ), "free seat while an eligible learner is waiting"

    # ---- internals (call only with the lock held) ----

    def _promote_one(self) -> Optional[str]:
        """Promote the earliest ELIGIBLE waitlisted learner into a free seat.
        Ineligible learners ahead of them are skipped and keep their position."""
        if len(self._enrolled) >= self._capacity:
            return None
        for candidate in self._waitlist:  # insertion order == FIFO
            if self._eligible(candidate):
                del self._waitlist[candidate]
                self._enrolled[candidate] = None
                return candidate
        return None

    def _eligible(self, learner_id: str) -> bool:
        return self._prerequisites <= self._learners.get(learner_id, set())

    def _position(self, learner_id: str) -> int:
        return list(self._waitlist).index(learner_id) + 1

    @staticmethod
    def _valid_id(learner_id) -> bool:
        return isinstance(learner_id, str) and learner_id.strip() != ""

    @classmethod
    def _require_valid_id(cls, learner_id) -> None:
        if not cls._valid_id(learner_id):
            raise ValueError("learner id must be a non-empty string")
