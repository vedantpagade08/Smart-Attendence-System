import unittest
from datetime import date, datetime, time, timezone

from faceattend.core.alerts import build_alerts
from faceattend.core.reports import build_report, build_subject_report
from faceattend.core.security import hash_password, verify_password

D = date(2026, 1, 5)
at = lambda h, m=0: datetime(2026, 1, 5, h, m, tzinfo=timezone.utc)
STUDENTS = [("A", "Asha", "12", "1", None), ("B", "Ben", "12", "2", None)]
LECTURES = [("12", D, time(10), time(11), "SCHEDULED")]


class CoreTests(unittest.TestCase):
    def status(self, events, lectures=LECTURES):
        return {r[0]: r[7] for r in build_report(STUDENTS, lectures, events, at(18))}

    def test_early_entry_counts_and_absentee_is_defaulter(self):
        self.assertEqual(self.status([("A", "ENTRY", at(9, 55))]), {"A": "OK", "B": "DEFAULTER"})

    def test_leaving_early_is_not_present(self):
        events = [("A", "ENTRY", at(10)), ("A", "EXIT", at(10, 10)), ("B", "ENTRY", at(10))]
        self.assertEqual(self.status(events), {"A": "DEFAULTER", "B": "OK"})

    def test_no_sightings_means_not_held(self):
        self.assertEqual(self.status([]), {"A": "NO DATA", "B": "NO DATA"})

    def test_each_subject_counted_separately(self):
        lectures = [("12", D, time(10), time(11), "SCHEDULED", "Maths"),
                    ("12", D, time(11), time(12), "SCHEDULED", "Physics")]
        events = [("A", "ENTRY", at(10)), ("A", "EXIT", at(11)), ("B", "ENTRY", at(10))]
        rows = build_subject_report(STUDENTS, lectures, events, at(18))
        self.assertEqual({(r[0], r[8]): r[6] for r in rows},
                         {("A", "Maths"): 100.0, ("A", "Physics"): 0.0,
                          ("B", "Maths"): 100.0, ("B", "Physics"): 100.0})

    def test_alerts(self):
        row = lambda sid, held, pct: [sid, sid, "12", "", 0, held, pct, "DEFAULTER", "Maths"]
        rows = [row("A", 4, 25.0), row("B", 4, 25.0), row("C", 1, 0.0), row("D", 4, 25.0), row("E", 4, 80.0)]
        contacts = {"A": ("a@x.test", "p@x.test"), "B": (None, None), "D": ("d@x.test", None)}
        found, missing = build_alerts(rows, contacts, recently_sent={"D"})
        self.assertEqual([(a["student_id"], a["to"]) for a in found], [("A", ["a@x.test", "p@x.test"])])
        self.assertEqual(missing, ["B"])

    def test_password(self):
        stored = hash_password("correct horse")
        self.assertTrue(verify_password("correct horse", stored))
        self.assertFalse(verify_password("wrong", stored))


if __name__ == "__main__":
    unittest.main()
