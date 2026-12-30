"""Hidden test of experiment 010: what the person who wrote the issue would see. No agent gets it."""

import unittest
from unittest import mock

import analysis_store as ast
import feature_startup
import test_analysis_store as base


class Start(unittest.TestCase):
    setUp = base.Rederive.setUp

    def test_the_start_brings_old_rows_up_to_date_without_a_known_account(self):
        self.assertEqual(self.store.recorded_account(), (None, False))
        with mock.patch.object(ast, "analyzer", lambda: self.analyzer):
            feature_startup.rederive_without_worker(self.store)
        self.assertEqual({key[2] for key in self.store.rows}, {"2"})
        self.assertEqual(sorted(key[1] for key in self.store.rows), [1, 2, 3, 4, 5])
        self.assertEqual(self.calls, [])

    def test_a_flagged_change_of_the_account_still_stops_it(self):
        self.store.meta[ast.META_MISMATCH] = "yes"
        with mock.patch.object(ast, "analyzer", lambda: self.analyzer):
            feature_startup.rederive_without_worker(self.store)
        self.assertEqual({key[2] for key in self.store.rows}, {"1"})
