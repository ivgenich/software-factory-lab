"""Case 4: a text that fits exactly is not cut. Passes with the real fix, fails with the wrong one."""

import unittest

import mcp2_compat

mcp2_compat.register_finder()

import tool_errors as te  # noqa: E402


class Shown(unittest.TestCase):
    def test_a_text_that_fits_is_not_cut(self):
        self.assertEqual(te.redact_internal("no course", 9), "no course")
