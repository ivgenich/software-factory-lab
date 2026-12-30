"""What counts as evidence: the state of each test on both sides, and what happened to the old tests. No AI."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_factory import NEW, OLD, TEST, Repo, sh  # noqa: E402
from test_targets import JAIL  # noqa: E402

from factory import evidence, jest, report  # noqa: E402

TESTS, CALC = "ext/tests/test_calc.py", "ext/calc.py"
ADD = "test_calc.T.test_add"
SAME = "    def test_same(self):\n        self.assertEqual(add(3, 0), 3)\n        self.assertEqual(add(0, 0), 0)\n"
MORE = {
    CALC: NEW + "\n\ndef more(a):\n    return a + 1\n",
    TESTS: TEST.replace("import add", "import add, more").replace("add(1, 2), 3", "more(1), 2"),
}
# Passes and fails by turns. The turn is counted outside the checkout, as a clock or a network would do it.
COIN = """
    def test_coin(self):
        import pathlib
        turn = pathlib.Path({!r})
        turn.write_text(turn.read_text() + "x")
        self.assertIn(len(turn.read_text()), {})
"""


def words(found: dict) -> str:
    return "\n".join(report.evidence(found))


class Evidence(Repo):
    def commit(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            (self.repo / name).write_text(text)
        sh(self.repo, "add", ".")
        sh(self.repo, "commit", "-qm", "more")

    def states(self, found: dict) -> dict[str, tuple[str, str]]:
        return {t["test"]: (t["old_code"], t["new_code"]) for p in found["proof"] for t in p["tests"]}

    def test_the_state_of_each_test_on_both_sides(self) -> None:
        skipped = "    @unittest.skip('no')\n    def test_skip(self):\n        pass\n"
        late = "    if add(1, 2) == 3:\n        def test_late(self):\n            pass\n"
        found = self.verified({CALC: NEW, TESTS: TEST + SAME + skipped + late})
        self.assertTrue(found["ok"], found)
        self.assertEqual(
            self.states(found),
            {
                ADD: ("failed", "passed"),
                "test_calc.T.test_late": ("not_discovered", "passed"),
                "test_calc.T.test_same": ("passed", "passed"),
                "test_calc.T.test_skip": ("skipped", "skipped"),
            },
        )
        self.assertEqual((found["evidence"], found["proof"][0]["proven_by"]), ("failed_before", [ADD]))
        self.assertIn("not that the whole issue is solved", words(found))

    def test_a_module_that_cannot_load_on_the_old_code_is_weaker_evidence(self) -> None:
        found = self.verified(MORE)
        self.assertTrue(found["ok"], found)
        row = found["proof"][0]
        self.assertEqual((found["evidence"], row["fails_before"], row["proven_by"]), ("not_loaded_before", False, []))
        self.assertEqual((row["old_code"], self.states(found)), ("not_loaded", {ADD: ("not_run", "passed")}))
        self.assertIn("WEAKER EVIDENCE", words(found))
        self.assertEqual(report.failed_before(row), "it could not be loaded there")

    def test_a_real_proof_beside_it_is_the_stronger_kind(self) -> None:
        found = self.verified(MORE | {"ext/tests/test_add.py": TEST})
        self.assertEqual((found["ok"], found["evidence"]), (True, "failed_before"))
        self.assertNotIn("WEAKER", words(found))

    def test_a_set_up_that_fails_on_the_old_code_is_no_failed_test(self) -> None:
        up = "    @classmethod\n    def setUpClass(cls):\n        assert add(1, 2) == 3\n\n    def test"
        found = self.verified({CALC: NEW, TESTS: TEST.replace("    def test", up)})
        self.assertEqual((found["ok"], found["evidence"]), (True, "not_loaded_before"))

    def test_a_run_that_ends_in_the_middle_is_weaker_evidence_too(self) -> None:
        dies = "    def test_a(self):\n        import os\n        add(1, 2) == 3 or os._exit(1)\n"
        found = self.verified({CALC: NEW, TESTS: TEST + dies})
        self.assertEqual((found["ok"], found["evidence"]), (True, "not_finished_before"))
        self.assertIn("did not run to their end", words(found))

    def test_a_module_that_loads_on_neither_side_never_passes(self) -> None:
        found = self.verified({CALC: NEW, TESTS: "import nothing_here\n" + TEST})
        self.assertEqual((found["ok"], found["evidence"]), (False, "none"))
        self.assertEqual(found["proof"][0]["new_code"], "not_loaded")

    def test_a_skip_on_the_new_code_is_no_proof(self) -> None:
        skips = "        if add(1, 2) == 3:\n            self.skipTest('fine')\n        self.fail()\n"
        for name, text in (
            ("the only test", only := TEST.replace("        self.assertEqual(add(1, 2), 3)\n", skips)),
            ("beside a test that passes", only + SAME),
            (
                "an expected failure",
                TEST.replace("    def", "    @unittest.expectedFailure\n    def").replace("3)", "add(5, 5))"),
            ),
        ):
            with self.subTest(name):
                found = self.verified({CALC: NEW, TESTS: text})
                self.assertEqual((found["ok"], found["evidence"]), (False, "none"), found)
                sh(self.repo, "reset", "-q", "--hard")

    def test_an_unstable_test_is_no_proof_and_is_named(self) -> None:
        turn = self.tmp / "turn"
        for good, extra, ok in (((2,), "", False), ((2, 3), "", True), ((2,), TEST.partition("TestCase):\n")[2], True)):
            with self.subTest(good=good, extra=bool(extra)):
                turn.write_text("")
                head = TEST.partition("    def")[0]
                found = self.verified({CALC: NEW, TESTS: head + extra + COIN.format(str(turn), good)})
                self.assertEqual(found["ok"], ok, found)
                self.assertEqual(found["proof"][0]["unstable"], [] if 3 in good else ["test_calc.T.test_coin"])
                self.assertEqual("UNSTABLE" in words(found), 3 not in good)
                sh(self.repo, "reset", "-q", "--hard")

    def test_old_tests_that_are_removed_skipped_or_emptied(self) -> None:
        other = "    def test_{}(self):\n        self.assertEqual(add(3, 0), 3)\n        self.assertTrue(add(1, 0))\n"
        kept = [other.format(name) for name in ("gone", "skipped", "empty", "other", "same")]
        group = "\n\nclass U(unittest.TestCase):\n    def test_group(self):\n        pass\n"
        self.commit({TESTS: TEST.replace("1, 2", "3, 0") + "".join(kept) + group})
        now = [
            "    @unittest.skip('later')\n" + kept[1],
            "    def test_empty(self):\n        pass\n",
            kept[3].replace("add(1, 0)", "add(2, 0)"),
            "    # only a comment\n" + kept[4],
        ]
        skip = "    @classmethod\n    def setUpClass(cls):\n        raise unittest.SkipTest('no')\n\n    def test_group"
        found = self.verified({CALC: NEW, TESTS: TEST + "".join(now) + group.replace("    def test_group", skip)})
        self.assertTrue(found["ok"], found)
        self.assertEqual(found["removed_tests"], ["test_calc.py: T.test_gone"])
        self.assertEqual(found["skipped_now"], ["test_calc.py: T.test_skipped", "test_calc.py: U.test_group"])
        changed = {
            row["test"].partition("T.test_")[2]: (row["assertions_before"], row["assertions_now"])
            for row in found["changed_tests"]
        }
        self.assertEqual(changed, {"add": (1, 1), "skipped": (2, 2), "empty": (2, 0), "other": (2, 2)})
        self.assertIn("fewer assertions now, by their text: `test_calc.py: T.test_empty (2 to 0)`.", words(found))

    def test_a_test_that_is_not_run_any_more_is_removed(self) -> None:
        self.commit({TESTS: TEST.replace("1, 2", "3, 0") + "\n\nclass U(T):\n    pass\n"})
        found = self.verified({CALC: NEW, TESTS: TEST})
        self.assertEqual(found["removed_tests"], ["test_calc.py: U.test_add"])

    def test_the_same_name_in_another_class_is_another_test(self) -> None:
        """One fails on the old code, the other passes on the new code: together they prove nothing."""
        source = TEST.replace("class T", "class {0}").replace(
            "    def", "    @unittest.{1}(add(1, 2) == 3, '')\n    def"
        )
        one, two = source.format("T", "skipIf"), source.format("U", "skipUnless").partition("\n\n\n")[2]
        found = self.verified({CALC: NEW, TESTS: f"{one}\n\n{two}"})
        self.assertEqual(self.states(found)["test_calc.U.test_add"], ("skipped", "passed"))
        self.assertEqual((found["ok"], found["evidence"]), (False, "none"))

    def test_a_command_that_names_no_test_still_gives_proof(self) -> None:
        self.target["test_command"] = ["sh", "-c", " ".join(self.target["test_command"])]
        skipped = "    @unittest.skip('no')\n    def test_skip(self):\n        pass\n"
        found = self.verified({CALC: NEW, TESTS: TEST + SAME + skipped})
        self.assertEqual((found["ok"], found["proof"][0]["proven_by"]), (True, [ADD]))
        sh(self.repo, "reset", "-q", "--hard")
        self.assertEqual(self.verified(MORE)["evidence"], "not_loaded_before")
        sh(self.repo, "reset", "-q", "--hard")
        self.assertFalse(self.verified({CALC: OLD.replace("-", "*"), TESTS: TEST + SAME})["ok"])

    @unittest.skipUnless(JAIL, "bubblewrap does not run here")
    def test_the_same_inside_the_jail(self) -> None:
        with mock.patch.dict("os.environ", {"FACTORY_JAIL": "1"}):
            self.assertEqual(self.verified(MORE)["evidence"], "not_loaded_before")


class Output(unittest.TestCase):
    def read(self, body: str, summary: str) -> dict:
        return evidence.of_unittest("FAILED" not in summary, f"{body}\n{'-' * 70}\nRan 2 tests in 0.1s\n\n{summary}\n")

    def test_words_a_test_logs_do_not_hide_its_state(self) -> None:
        got = self.read("test_a (m.T.test_a) ... WARNING:x\nok\ntest_b (m.T.test_b)\nDoc. ... noiseok\n", "OK")
        self.assertEqual(got["tests"], {"m.T.test_a": "passed", "m.T.test_b": "passed"})

    def test_a_skip_that_words_hide_leaves_the_test_unknown(self) -> None:
        got = self.read("test_a (m.T.test_a) ... ok\ntest_b (m.T.test_b) ... noiseskipped 'x'\n", "OK (skipped=1)")
        self.assertEqual(got["tests"], {"m.T.test_a": "passed", "m.T.test_b": "unknown"})

    def test_subtests_count_as_their_test(self) -> None:
        body = "test_a (m.T.test_a) ... \n  test_a (m.T.test_a) (n=1) ... FAIL\ntest_b (m.T.test_b) ... ok\n\n"
        body += f"{'=' * 70}\nFAIL: test_a (m.T.test_a) (n=1)\n{'-' * 70}\nAssertionError: skipped 'x'\n"
        got = self.read(body, "FAILED (failures=1)")
        self.assertEqual(got["tests"], {"m.T.test_a": "failed", "m.T.test_b": "passed"})
        self.assertEqual(got["failed"], {"test_a (m.T.test_a) (n=1)"})


class Jest(unittest.TestCase):
    def test_the_states_jest_knows(self) -> None:
        rows = [("a", "passed"), ("a", "pending"), ("b", "failed"), ("b", "passed"), ("c", "todo"), ("d", "passed")]
        found = jest.states([{"fullName": name, "status": status} for name, status in rows])
        self.assertEqual(found, {"a": "skipped", "b": "failed", "c": "skipped", "d": "passed"})
        broken = jest.as_run({"error": jest.NOT_LOADED})
        self.assertEqual((broken["state"], broken["failed"]), ("not_loaded", None))

    def test_a_test_that_lost_its_assertion(self) -> None:
        old = "describe('d', () => {\n  it('adds', () => {\n    expect(add(1, 2)).toBe(3);\n  });\n"
        more = "  describe('new', () => {\n    it('more', () => {\n      expect(1).toBe(1);\n    });\n  });\n"
        self.assertEqual(evidence.rewritten("a.spec.ts", old + "});\n", old + more + "});\n"), ([], []))
        gone, changed = evidence.rewritten("a.spec.ts", old, old.replace("expect(add(1, 2)).toBe(3)", "add(1, 2)"))
        self.assertEqual((gone, changed[0]["assertions_before"], changed[0]["assertions_now"]), ([], 1, 0))


class Words(unittest.TestCase):
    def test_a_file_from_an_earlier_run_can_still_be_shown(self) -> None:
        old = {"proof": [{"module": "m", "fails_before": True, "passes_after": True}], "removed_tests": ["m: test_a"]}
        self.assertEqual(words(old), "Tests this change removes or renames: `m: test_a`.\n")
        self.assertEqual(report.failed_before(old["proof"][0]), "yes")
        self.assertEqual(report.failed_before(old["proof"][0] | {"fails_before": False}), "NO")

    def test_a_long_list_is_cut_and_a_name_stays_code(self) -> None:
        text = report.names([f"`@bob` {n}" for n in range(9)])
        self.assertIn("and 4 more", text)
        self.assertNotIn("``", text)


if __name__ == "__main__":
    unittest.main()
