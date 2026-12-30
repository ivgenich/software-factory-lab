"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import time

import garmin_guard as gg
import login_retry as lr
import test_login_retry as base
import tool_errors as te


def only_ours(case):
    """Leave out the tests that come with the class whose set-up is used here."""
    for name in dir(case):
        if name.startswith("test") and name not in vars(case):
            setattr(case, name, None)
    return case


@only_ours
class Clock(base.Retry):
    def test_a_limit_from_a_wrong_clock_holds_nothing(self):
        for until in (time.time() + 10 * 365 * 86400, time.time() + 365 * 86400):
            with self.subTest(until):
                self.shared({"rate_limited": until})
                self.guard._state.state.cooldowns["rate_limited"] = until
                self.guard.before_call(gg.TOOL)
                self.store()
                self.start()
                self.assertEqual(self.garmin.take(), ["socialProfile", "user-settings"])
                self.assertEqual(lr.login_state(), "ready")

    def test_a_real_limit_still_holds(self):
        self.shared({"rate_limited": time.time() + gg.WORKER_PAUSE[te.RATE_LIMITED]})
        self.store()
        self.start()
        self.assertEqual(self.garmin.take(), [])
