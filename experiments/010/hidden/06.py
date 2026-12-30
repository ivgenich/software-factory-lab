"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import datetime as dt
import time
from unittest import mock

import analysis_store as ast
import jobqueue
import test_analysis_jobs as base


def only_ours(case):
    """Leave out the tests that come with the class whose set-up is used here."""
    for name in dir(case):
        if name.startswith("test") and name not in vars(case):
            setattr(case, name, None)
    return case


@only_ours
class Empty(base.Backfill):
    def test_an_activity_with_nothing_in_it_is_tried_once(self):
        bare = base.TODAY.toordinal() * 10 + 1
        tried = []

        def analyze(client, aid, rules="1"):
            if aid == bare:
                tried.append(aid)
                client.get_activity(aid)
                raise ValueError("analysis: the activity has no date or no laps to store")
            return base.fake_analyze(client, aid, rules)

        ast.set_analyzer(ast.Analyzer("1", analyze, lambda e: {"rules_version": "1"}))
        for _ in range(4):
            self.sweep()
            self.run_all()
            self.now += dt.timedelta(days=1)
        self.assertEqual(len(tried), 1)


@only_ours
class Slow(base.RealAnalyzer):
    def test_laps_that_come_too_late_are_asked_for_again(self):
        import analyze_activity as aa

        class Late(self.sup.FakeClient):
            def get_activity_splits(self, activity_id):
                time.sleep(0.4)
                return super().get_activity_splits(activity_id)

        with mock.patch.object(aa, "CALL_TIMEOUT_S", 0.1):
            _, row, _ = self.run_one(Late(self.sup.fixture("ride_zwift_linked")))
        self.assertEqual(row.status, jobqueue.QUEUED)
        self.assertEqual(self.astore.rows, {})
