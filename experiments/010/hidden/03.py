"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import asyncio
import datetime as dt
import json
import unittest
from unittest import mock

import analysis_store as ast
import analysis_tools as atools
import analyze_activity as aa
import daily_status as ds
import test_analyze_support as sup


class GarminConnectConnectionError(Exception):
    __module__ = "garminconnect.exceptions"


class Kept(unittest.TestCase):
    def test_a_poorer_second_answer_does_not_replace_the_stored_result(self):
        class Stats:
            def get_stats(self, day):
                return {"userProfileId": 4242}

        def today():
            return dt.date(2026, 3, 20)

        store = ast.MemoryAnalysisStore(today=today)
        atools.configure(atools.AnalysisService(lambda: store, today, lambda: Stats()))
        self.addCleanup(atools.configure, None)

        def call(name, failing=None):
            data, tools = sup.fixture(name), []
            fail = {failing: GarminConnectConnectionError("Garmin Connect API error 503")} if failing else {}

            class App:
                def tool(self):
                    return lambda fn: tools.append(fn) or fn

            aa.register_tools(App(), lambda: sup.FakeClient(data, fail=fail))
            with mock.patch.object(ds, "_upstream", sup.upstream):
                return json.loads(asyncio.run(tools[0](str(data["activity_id"]))))

        def compliance():
            (row,) = store.rows.values()
            return row["metrics"]["values"].get("interval_compliance")

        for name, failing in (
            ("run_intervals", "query_garmin_graphql"),
            ("run_intervals", "get_workout_by_id"),
            ("ride_zwift_linked", "get_cycling_ftp"),
        ):
            with self.subTest(fixture=name, failing=failing):
                store.rows.clear()
                call(name)
                good = compliance()
                self.assertIsInstance(good, float)
                call(name, failing)
                self.assertEqual(compliance(), good)
