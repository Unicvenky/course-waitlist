# Design Specification: Course Waitlist (single offering)

## 1. Scope and service boundary
One in-memory `OfferingService` per course offering. It owns: enrollment, drop, FIFO waitlist, prerequisite eligibility. No starter project was supplied, so this uses the brief's fallback (small service, in-memory store, no frontend/DB/payments/catalog).

Public API (`waitlist/service.py`):

| Method | Result |
|---|---|
| `enroll(learner_id) -> EnrollResult` | `ENROLLED`, `WAITLISTED(position)`, `ALREADY_ENROLLED`, `ALREADY_WAITLISTED(position)`, `INELIGIBLE`, `INVALID_LEARNER` |
| `drop(learner_id) -> DropResult` | `DROPPED(promoted_learner_id\|None)`, `NOT_ENROLLED`, `INVALID_LEARNER` |
| `snapshot()`, `check_invariants()` | read-only state view / invariant assertion (used by tests) |
| `register_learner`, `set_completed_courses` | stand-in for the learner records a starter would supply |

Requests never raise for bad input; they return a status with a message. Only constructor/registration misuse raises `ValueError`.

## 2. Data model
- `_enrolled`: insertion-ordered dict used as an ordered set.
- `_waitlist`: insertion-ordered dict; insertion order **is** the FIFO order (O(1) membership, ordered iteration).
- `_learners`: `learner_id -> set(completed course codes)`.
- `capacity: int >= 0`, `prerequisites: frozenset[str]`.

## 3. Invariants (checked by `check_invariants()` in tests)
1. `len(enrolled) <= capacity`.
2. A learner is never in `enrolled` and `waitlist` at once, and never appears twice in either.
3. After any operation, if a seat is free, no *eligible* learner is waiting (seats are not left idle while someone who qualifies is queued).
4. Waitlist order only changes by removal of the promoted learner; no reordering.

## 4. Assumptions and policies
**Prerequisite rule:** a learner is eligible iff the offering's prerequisite set is a subset of their completed courses (all required). Empty prerequisite set => everyone registered is eligible.

**Ineligible learner, at request time:** rejected with `INELIGIBLE`. Not enrolled, not waitlisted (the queue only ever contains learners who qualified when they joined).

**Ineligible learner, at promotion time** (e.g. a completion was revoked after they queued): **skipped but retained.** They keep their queue position and are reconsidered on the next opening. Rationale: no silent deletion of someone's place due to a possibly temporary data change; the policy is deterministic and testable. If nobody waiting is eligible, the seat stays free.

**Other assumptions**
- Eligibility is evaluated on current learner data at the moment of each decision.
- A drop of a learner who is only waitlisted returns `NOT_ENROLLED` (leaving the waitlist is out of the stated scope).
- A learner who drops and re-enrolls joins the back of the queue if the course is full.
- Changing a learner's completed courses does not evict an already-enrolled learner.
- Learner ids are non-empty strings; unknown ids return `INVALID_LEARNER`.

## 5. Waitlist-promotion rule
On a successful drop, one seat opens. Walk `_waitlist` front to back; promote the first eligible learner (remove from waitlist, add to enrolled) in the **same critical section** as the drop, so no other request can take the seat in between.

## 6. Concurrency approach
A single `threading.RLock` guards every read-modify-write (`enroll`, `drop`, `snapshot`, `check_invariants`, learner updates). Check-then-act sequences (duplicate check, capacity check, insert) are therefore atomic. Concurrency tests: 60 simultaneous enrolls into 5 seats; 40 simultaneous duplicate enrolls of one learner; 30 simultaneous duplicate drops (exactly one `DROPPED`, exactly one promotion).

## 7. Tradeoffs
- One coarse lock: simple and obviously correct for one offering; throughput is not a goal here.
- In-memory only: state is lost on restart. A persistent version would need a transaction (or a unique constraint on `(offering, learner)` plus row locking) to give the same guarantees across processes. A lock does not protect multiple processes.
- `_position()` is O(n); acceptable for waitlist sizes in scope.

## 8. Limitations / follow-up risks (within scope)
- No persistence or multi-process safety (see above).
- No way to leave the waitlist voluntarily; no notification on promotion (the promoted id is only returned to the dropper's call).
- Retained-but-ineligible learners can sit in the queue indefinitely; a real system may want an expiry or an explicit "remove" policy.
- Eligibility is a plain subset check: no grades/minimum scores, equivalencies, co-requisites or time windows.
- Capacity changes after creation are not supported (a capacity increase would need a "fill free seats" pass; `_promote_one` is written so that is a small addition).
- GIL note: the concurrency tests pass, but they would also likely pass on some racy code under CPython's GIL; the lock's necessity is argued by design, not proven by the tests.
