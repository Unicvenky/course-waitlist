import threading
import unittest

from waitlist import DropStatus, EnrollStatus, OfferingService

PREREQ = "CS101"


def make(capacity=2, prereqs=(PREREQ,), learners=None):
    """Service with learners a..z registered as eligible unless overridden."""
    svc = OfferingService(capacity, prereqs)
    for lid in learners or "abcdefgh":
        svc.register_learner(lid, [PREREQ])
    return svc


class CapacityTests(unittest.TestCase):
    def test_enroll_when_capacity_available(self):
        svc = make(capacity=2)
        self.assertEqual(svc.enroll("a").status, EnrollStatus.ENROLLED)
        self.assertEqual(svc.enroll("b").status, EnrollStatus.ENROLLED)
        self.assertEqual(svc.snapshot()["enrolled"], ["a", "b"])
        svc.check_invariants()

    def test_full_course_waitlists_eligible_learner_in_order(self):
        svc = make(capacity=1)
        svc.enroll("a")
        r1, r2 = svc.enroll("b"), svc.enroll("c")
        self.assertEqual((r1.status, r1.waitlist_position), (EnrollStatus.WAITLISTED, 1))
        self.assertEqual((r2.status, r2.waitlist_position), (EnrollStatus.WAITLISTED, 2))
        self.assertEqual(svc.snapshot()["waitlist"], ["b", "c"])

    def test_zero_capacity_waitlists_everyone_eligible(self):
        svc = make(capacity=0)
        self.assertEqual(svc.enroll("a").status, EnrollStatus.WAITLISTED)

    def test_bad_capacity_rejected(self):
        for bad in (-1, 1.5, "3", True, None):
            with self.assertRaises(ValueError):
                OfferingService(bad)


class DuplicateRequestTests(unittest.TestCase):
    def test_duplicate_enroll_creates_no_second_record(self):
        svc = make(capacity=2)
        svc.enroll("a")
        self.assertEqual(svc.enroll("a").status, EnrollStatus.ALREADY_ENROLLED)
        self.assertEqual(svc.snapshot()["enrolled"], ["a"])

    def test_duplicate_waitlist_request_keeps_single_entry_and_position(self):
        svc = make(capacity=1)
        svc.enroll("a")
        svc.enroll("b")
        svc.enroll("c")
        r = svc.enroll("b")
        self.assertEqual((r.status, r.waitlist_position), (EnrollStatus.ALREADY_WAITLISTED, 1))
        self.assertEqual(svc.snapshot()["waitlist"], ["b", "c"])

    def test_waitlisted_learner_cannot_double_up_after_promotion(self):
        svc = make(capacity=1)
        svc.enroll("a")
        svc.enroll("b")
        svc.drop("a")  # b promoted
        self.assertEqual(svc.enroll("b").status, EnrollStatus.ALREADY_ENROLLED)
        svc.check_invariants()


class PromotionTests(unittest.TestCase):
    def test_fifo_promotion_on_drop(self):
        svc = make(capacity=1)
        for lid in "abcd":
            svc.enroll(lid)
        r = svc.drop("a")
        self.assertEqual((r.status, r.promoted_learner_id), (DropStatus.DROPPED, "b"))
        self.assertEqual(svc.snapshot(), {"capacity": 1, "enrolled": ["b"], "waitlist": ["c", "d"]})
        self.assertEqual(svc.drop("b").promoted_learner_id, "c")
        svc.check_invariants()

    def test_drop_with_empty_waitlist_just_frees_seat(self):
        svc = make(capacity=2)
        svc.enroll("a")
        r = svc.drop("a")
        self.assertEqual((r.status, r.promoted_learner_id), (DropStatus.DROPPED, None))
        self.assertEqual(svc.enroll("b").status, EnrollStatus.ENROLLED)

    def test_dropped_learner_can_rejoin_at_back_of_queue(self):
        svc = make(capacity=1)
        svc.enroll("a")
        svc.enroll("b")
        svc.drop("a")  # b in
        self.assertEqual(svc.enroll("a").status, EnrollStatus.WAITLISTED)


class PrerequisiteTests(unittest.TestCase):
    def test_ineligible_learner_not_enrolled_when_seat_free(self):
        svc = make(capacity=2)
        svc.register_learner("x", [])
        self.assertEqual(svc.enroll("x").status, EnrollStatus.INELIGIBLE)
        self.assertEqual(svc.snapshot()["enrolled"], [])

    def test_ineligible_learner_not_waitlisted_when_full(self):
        svc = make(capacity=1)
        svc.enroll("a")
        svc.register_learner("x", ["OTHER"])
        self.assertEqual(svc.enroll("x").status, EnrollStatus.INELIGIBLE)
        self.assertEqual(svc.snapshot()["waitlist"], [])

    def test_all_prerequisites_required(self):
        svc = OfferingService(1, ["A", "B"])
        svc.register_learner("p", ["A"])
        svc.register_learner("q", ["A", "B", "C"])
        self.assertEqual(svc.enroll("p").status, EnrollStatus.INELIGIBLE)
        self.assertEqual(svc.enroll("q").status, EnrollStatus.ENROLLED)

    def test_no_prerequisites_means_everyone_eligible(self):
        svc = OfferingService(1)
        svc.register_learner("p")
        self.assertEqual(svc.enroll("p").status, EnrollStatus.ENROLLED)

    def test_ineligible_at_front_is_skipped_and_retained(self):
        """Policy: skip but keep position; next eligible learner is promoted."""
        svc = make(capacity=1)
        svc.enroll("a")
        svc.enroll("b")
        svc.enroll("c")
        svc.set_completed_courses("b", [])  # b loses eligibility while waiting
        r = svc.drop("a")
        self.assertEqual(r.promoted_learner_id, "c")
        self.assertEqual(svc.snapshot()["waitlist"], ["b"])  # retained, not removed
        svc.check_invariants()

    def test_retained_learner_promoted_later_once_eligible_again(self):
        svc = make(capacity=1)
        svc.enroll("a")
        svc.enroll("b")
        svc.enroll("c")
        svc.set_completed_courses("b", [])
        svc.drop("a")  # c promoted, b retained
        svc.set_completed_courses("b", [PREREQ])
        self.assertEqual(svc.drop("c").promoted_learner_id, "b")

    def test_all_waiters_ineligible_leaves_seat_free_and_queue_intact(self):
        svc = make(capacity=1)
        svc.enroll("a")
        svc.enroll("b")
        svc.set_completed_courses("b", [])
        r = svc.drop("a")
        self.assertEqual((r.status, r.promoted_learner_id), (DropStatus.DROPPED, None))
        self.assertEqual(svc.snapshot(), {"capacity": 1, "enrolled": [], "waitlist": ["b"]})
        svc.check_invariants()  # b is ineligible, so a free seat is legal here


class InvalidRequestTests(unittest.TestCase):
    def test_invalid_enroll_ids(self):
        svc = make()
        for bad in ("", "   ", None, 5):
            self.assertEqual(svc.enroll(bad).status, EnrollStatus.INVALID_LEARNER)
        self.assertEqual(svc.enroll("ghost").status, EnrollStatus.INVALID_LEARNER)
        self.assertEqual(svc.snapshot()["enrolled"], [])

    def test_invalid_drop_ids(self):
        svc = make()
        for bad in ("", None, 5):
            self.assertEqual(svc.drop(bad).status, DropStatus.INVALID_LEARNER)

    def test_drop_never_enrolled(self):
        svc = make()
        self.assertEqual(svc.drop("a").status, DropStatus.NOT_ENROLLED)
        self.assertEqual(svc.drop("ghost").status, DropStatus.NOT_ENROLLED)

    def test_repeated_drop_does_not_double_promote_or_corrupt(self):
        svc = make(capacity=1)
        svc.enroll("a")
        svc.enroll("b")
        svc.enroll("c")
        self.assertEqual(svc.drop("a").promoted_learner_id, "b")
        before = svc.snapshot()
        self.assertEqual(svc.drop("a").status, DropStatus.NOT_ENROLLED)
        self.assertEqual(svc.snapshot(), before)
        svc.check_invariants()

    def test_dropping_a_waitlisted_learner_is_not_a_drop(self):
        svc = make(capacity=1)
        svc.enroll("a")
        svc.enroll("b")
        self.assertEqual(svc.drop("b").status, DropStatus.NOT_ENROLLED)
        self.assertEqual(svc.snapshot()["waitlist"], ["b"])


class ConcurrencyTests(unittest.TestCase):
    def _run(self, fns):
        barrier = threading.Barrier(len(fns))
        results = [None] * len(fns)

        def worker(i, fn):
            barrier.wait()
            results[i] = fn()

        threads = [threading.Thread(target=worker, args=(i, f)) for i, f in enumerate(fns)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return results

    def test_concurrent_enrollments_never_exceed_capacity(self):
        ids = [f"l{i}" for i in range(60)]
        svc = make(capacity=5, learners=ids)
        results = self._run([lambda l=l: svc.enroll(l) for l in ids])
        snap = svc.snapshot()
        self.assertEqual(len(snap["enrolled"]), 5)
        self.assertEqual(len(snap["waitlist"]), 55)
        self.assertEqual(sum(r.status == EnrollStatus.ENROLLED for r in results), 5)
        svc.check_invariants()

    def test_concurrent_duplicate_enrollment_creates_one_record(self):
        svc = make(capacity=1)
        results = self._run([lambda: svc.enroll("a") for _ in range(40)])
        self.assertEqual(sum(r.status == EnrollStatus.ENROLLED for r in results), 1)
        self.assertEqual(svc.snapshot()["enrolled"], ["a"])

    def test_concurrent_duplicate_drops_promote_exactly_once(self):
        svc = make(capacity=1)
        for l in "abc":
            svc.enroll(l)
        results = self._run([lambda: svc.drop("a") for _ in range(30)])
        self.assertEqual(sum(r.status == DropStatus.DROPPED for r in results), 1)
        self.assertEqual(svc.snapshot(), {"capacity": 1, "enrolled": ["b"], "waitlist": ["c"]})
        svc.check_invariants()


if __name__ == "__main__":
    unittest.main()
