"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import datetime as dt

import test_analysis_jobs as base


class Busy(base.FakeGarmin):
    """Eight activities a day, in pages, newest first: more than a hundred in every two weeks."""

    def connectapi(self, path, params=None):
        self._enter("connectapi", params["endDate"])
        first, day = (dt.date.fromisoformat(params[key]) for key in ("startDate", "endDate"))
        rows = []
        while day >= first:
            if 0 <= (base.TODAY - day).days <= 40:
                rows += [self._act(day, k, "running") for k in range(1, 9)]
            day -= dt.timedelta(days=1)
        start = int(params.get("start", 0))
        return rows[start : start + int(params["limit"])]


class Window(base.Harness):
    def test_every_activity_of_a_busy_window_is_found(self):
        seen = set()
        self.worker.garmin = Busy(self.clock)
        for handler in ("_garmin", "client"):
            if hasattr(self.worker, handler):
                setattr(self.worker, handler, self.worker.garmin)
        for _ in range(30):  # the daily share of calls may spread the work over some days
            for kind, key, payload in base.aj.scheduled_jobs(self.now.date()):
                self.queue.enqueue(kind, key, payload)
            self.run_all()
            self.now += dt.timedelta(days=1)
            self.clock.t += 86400
        seen = {key[1] for key in self.astore.rows}
        days = [base.TODAY - dt.timedelta(days=n) for n in range(1, 29)]
        wanted = {day.toordinal() * 10 + k for day in days for k in range(1, 9)}
        self.assertEqual(len(wanted - seen), 0)
