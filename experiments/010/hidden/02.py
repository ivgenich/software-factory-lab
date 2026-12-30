"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import unittest

import analysis_trend as at
import test_analysis_store as base


class Trend(unittest.TestCase):
    metrics = base.SessionMetrics.metrics

    def ride(self, laps):
        seconds = sum(lap["s"] for lap in laps)
        known = {"np": 180.0, "avg_power": 150.0, "avg_hr": 125.0}
        return self.metrics(
            {"sport": "bike", "date": "2026-12-09", "type": "virtual_ride", "seconds": seconds, "laps": laps} | known
        )

    def test_an_interval_ride_nobody_planned_is_not_steady(self):
        laps = [{"s": 600.0, "p": 120.0, "hr": 110.0}]
        for _ in range(4):
            laps += [{"s": 180.0, "p": 260.0, "hr": 150.0}, {"s": 120.0, "p": 100.0, "hr": 120.0}]
        laps.append({"s": 600.0, "p": 110.0, "hr": 105.0})
        self.assertNotIn("ef", self.ride(laps)["values"])

    def test_a_steady_ride_still_counts(self):
        laps = [{"s": 600.0, "p": 120.0, "hr": 110.0}] + [{"s": 600.0, "p": 200.0, "hr": 135.0} for _ in range(4)]
        self.assertIn("ef", self.ride(laps)["values"])

    def swim(self, lengths):
        laps = [{"s": 196.1, "m": 125.0, "kind": "active"}]
        return self.metrics(
            {"sport": "swim", "date": "2026-12-09", "pool_m": 25.0, "seconds": 196.1, "meters": 125.0}
            | {"lengths": lengths, "laps": laps}
        )

    def test_the_best_100_m_is_the_one_of_the_swims_own_answer(self):
        normal = {"lap": 1, "m": 25.0, "n": 17, "stroke": "freestyle", "cls": "normal"}
        drill = {"lap": 1, "m": 25.0, "n": 0, "stroke": "drill", "cls": "drill"}
        lengths = [normal | {"s": s} for s in (36.6, 36.5, 36.4, 36.6)] + [drill | {"s": 50.0}]
        self.assertEqual(self.swim(lengths)["values"]["best_effort:pace_100m"], 146.1)
        got = self.swim([drill | {"s": row["s"]} for row in lengths])
        self.assertNotIn("best_effort:pace_100m", got["values"])
        self.assertIsNotNone(at.METRICS_VERSION)
