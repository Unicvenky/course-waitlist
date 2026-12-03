# Course Waitlist (single offering)

Enrollment, drop, and FIFO waitlist promotion for one course offering. Pure Python 3 standard library; no install step.

## Run the tests
```bash
cd course-waitlist
python3 -m unittest discover -v     # 25 tests
# optional, if pytest is installed:
python3 -m pytest -q
```

## Use it
```python
from waitlist import OfferingService

svc = OfferingService(capacity=1, prerequisites=["CS101"])
for lid in ("a", "b", "c"):
    svc.register_learner(lid, ["CS101"])

svc.enroll("a")   # ENROLLED
svc.enroll("b")   # WAITLISTED, position 1
svc.enroll("c")   # WAITLISTED, position 2
svc.drop("a")     # DROPPED, promoted_learner_id == "b"
print(svc.snapshot())
```

## Layout
- `waitlist/service.py`: implementation
- `tests/test_service.py`: tests (capacity, full, duplicates, FIFO, prerequisites, invalid/repeated drops, concurrency)
- `DESIGN.md`: design spec, assumptions, invariants, limitations
- `AI_USE_RECORD.md`: AI prompt/use record and verification evidence
