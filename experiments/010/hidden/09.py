"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import time
import unittest

import test_analyze_activity as base
import test_analyze_support as sup


def seconds(count):
    """How long the answer about an activity with COUNT laps takes: the best of two."""
    data = sup.fixture("ride_zwift_unlinked")
    splits = data["responses"]["get_activity_splits"]
    many = splits["lapDTOs"] * count
    splits["lapDTOs"] = [
        lap | {"duration": 60.0, "averagePower": 100.0 + (i % 977) / 5.0} for i, lap in enumerate(many[:count])
    ]
    found = []
    for _ in range(2):
        started = time.perf_counter()
        base.run("ride_zwift_unlinked", client=sup.FakeClient(data))
        found.append(time.perf_counter() - started)
    return min(found)


class Laps(unittest.TestCase):
    def test_the_time_does_not_explode_with_the_laps(self):
        # Four times the laps: about 4 times as long when it grows evenly, 16 times when every lap looks at every other.
        self.assertLess(seconds(20_000), 8 * seconds(5_000) + 0.3)
