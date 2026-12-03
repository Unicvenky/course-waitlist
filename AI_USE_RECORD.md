# AI Prompt and Use Record

> **Candor note:** In this submission, an AI assistant (Claude) produced the first draft of the code, tests, and docs from a single request. The entries below describe what the AI did and the verification actually run in that session. **Before submitting, add your own review notes** in the "Candidate review" lines (what you read, changed, or rejected). Do not submit claims of review you have not done.

No credentials, secrets, or personal data were included in any prompt.

## Entry 1: Task decomposition and implementation
**Prompt (summary):** Provided the assessment brief (Focused AI-Assisted Engineering Assessment: Course Waitlist) and asked the assistant to complete the assignment.

**AI response (summary):** Found no starter project in the workspace, so chose the brief's fallback (in-memory Python service, no frontend/DB). Proposed: one `OfferingService`, ordered-dict waitlist, single `RLock`, status-returning API (no exceptions for bad requests), and the policy "reject ineligible at request time; skip-but-retain at promotion time".

| Suggestion | Decision | Files/decisions informed |
|---|---|---|
| Fallback to in-memory Python service | Accepted | whole project |
| Insertion-ordered dict as FIFO queue + O(1) membership | Accepted | `service.py` |
| One coarse `RLock` around all mutations | Accepted | `service.py`, concurrency tests |
| Ineligible at promotion: skip and retain (not delete) | Accepted | `DESIGN.md` §4, tests |
| Dropping a waitlisted-only learner returns `NOT_ENROLLED` | Accepted as a scope limit | `DESIGN.md` §4/§8 |
| Extra `check_invariants()` helper | Accepted | tests |

**Candidate review:** _(fill in: what you read, any edits or rejections, e.g. whether you prefer skip-and-remove or a leave-waitlist operation)_

## Entry 2: Test generation
**Prompt (summary):** (same request) Tests must cover capacity, full, duplicates, FIFO, prerequisite failure, invalid/repeated drops, concurrency.

**AI response (summary):** 25 `unittest` tests plus 3 threaded tests using a barrier to start threads together.

| Suggestion | Decision |
|---|---|
| unittest (stdlib) rather than pytest-only | Accepted (also runs under pytest) |
| Barrier-synchronised concurrency tests | Accepted |

**Verification evidence (run in the session):**
1. `python3 -m unittest discover -v` -> 25 tests OK; `python3 -m pytest -q` -> 25 passed.
2. Mutation checks: changing promotion to LIFO made 3 tests fail; changing the retain policy to delete ineligible waiters made 3 tests error. The original code was restored and re-run green (25 OK).
3. Not verified: a no-lock mutation was **not** run, so the concurrency tests are not proven to detect a missing lock (CPython's GIL may hide races). Stated in `DESIGN.md` §8.

**Candidate review:** _(fill in: any test you added, changed, or found weak)_

## Entry 3: Design specification
**Prompt (summary):** (same request) Produce a proportionate design spec.
**AI response (summary):** `DESIGN.md` with boundary, data model, invariants, policy, concurrency, tradeoffs, limitations. **Accepted** as a draft; assumptions should be confirmed by the candidate.

**Candidate review:** _(fill in)_
