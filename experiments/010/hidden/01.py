"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import unittest

import test_compare_periods as base


class Pace(unittest.TestCase):
    def test_a_session_without_a_distance_does_not_change_pace_or_speed(self):
        for name, distance in (("zero", 0.0), ("null", None), ("absent", "absent")):
            with self.subTest(distance=name):
                rows = [
                    base.act(1, "2026-03-03 07:00", "running", 6.0, 33, 140, 40.0),
                    base.act(2, "2026-03-04 07:00", "treadmill_running", 0.0, 33, 138, 38.0),
                    base.act(3, "2026-03-05 07:00", "road_biking", 30.0, 60, 130, 70.0),
                    base.act(4, "2026-03-06 07:00", "indoor_cycling", 0.0, 60, 128, 65.0),
                    base.act(5, "2026-02-24 07:00", "running", 6.0, 33, 139, 40.0),
                    base.act(6, "2026-02-25 07:00", "road_biking", 30.0, 60, 129, 70.0),
                ]
                for row in (rows[1], rows[3]):
                    if distance == "absent":
                        del row["distance"]
                    else:
                        row["distance"] = distance
                out = base.build(base.FakeClient(rows), "2026-03-02", "2026-03-08")
                run, bike = out["period"]["by_sport"]["run"], out["period"]["by_sport"]["bike"]
                self.assertEqual((run["sessions"], run["km"], run["hours"]), (2, 6.0, 1.1))
                self.assertEqual((bike["sessions"], bike["km"], bike["hours"]), (2, 30.0, 2.0))
                self.assertEqual((run["pace_min_km"], bike["speed_kmh"]), ("5:30", 30.0))
                self.assertEqual(out["change"]["by_sport"]["run"]["pace_sec_per_km"], 0)
                self.assertEqual(out["change"]["by_sport"]["bike"]["speed_kmh"], {"diff": 0.0, "pct": 0})
