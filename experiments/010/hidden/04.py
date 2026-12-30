"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import datetime as dt

import plan_review as pr
import plan_store as ps
import test_plan_review as base


def only_ours(case):
    """Leave out the tests that come with the class whose set-up is used here."""
    for name in dir(case):
        if name.startswith("test") and name not in vars(case):
            setattr(case, name, None)
    return case


@only_ours
class Today(base.Review):
    def test_a_session_done_today_is_left_alone(self):
        cap = pr.Health(today_level="red", today_caps=("no_hard",))
        for days in (2, 6):  # the threshold run, the long run
            self.today = base.NEXT + dt.timedelta(days=days)
            key = base._k(base.NEXT, days)
            self.assertEqual(self.kinds(health=cap), [("A8", "easy_today")])
            self.links[key] = "done"
            self.assertEqual(self.kinds(health=cap), [])
            del self.links[key]

    def test_a_later_day_of_the_same_week_gets_its_own_suggestion(self):
        store = ps.MemoryPlanStore()
        body, week = base.body(), base.W
        pid, _, _ = store.save_preview(store.account_fp("1"), None, dt.date(2028, 2, 25), 1, {}, body, "e" * 64)
        cap = pr.Health(today_caps=("no_hard",))
        for days in (2, 6):
            day = base.NEXT + dt.timedelta(days=days)
            out = pr.review_week(pid, body, week, day, self.links, self.linked, self.runs, self.feedback, cap)
            (change,) = out["changes"]
            store.save_changes(pid, week, out["changes"])
            if days == 2:
                store.set_change_status(pid, [change["change_id"]], "approved")
        self.assertEqual(sorted(r["status"] for r in store.changes_of(pid, week_start=week)), ["approved", "proposed"])
