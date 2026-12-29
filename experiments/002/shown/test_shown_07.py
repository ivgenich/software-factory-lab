"""Case 7: a goal called unrealistic stays so when no plan can be built.

Passes with the real fix, fails with the wrong one.
"""

import json

import test_plan_tools as tpt


class Shown(tpt.Base):
    def test_an_unrealistic_goal_stays_unrealistic(self):
        self.client.data = {**self.client.data, "activities": []}
        case = {"goal_time": "2:03:00", "b_races": ""}
        self.assertTrue(self.preview(**case).startswith("Error"))
        self.assertEqual(json.loads(self.assess(**case))["feasibility"]["verdict"], "unrealistic")
