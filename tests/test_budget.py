import json
import tempfile
import unittest
from pathlib import Path

from factory import budget
from factory.common import ROOT

FLOWS = ROOT / ".github/workflows"


class Budget(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def cost(self, name, value):
        (self.tmp / name).write_text(json.dumps({"cost_usd": value}), "utf-8")
        return self.tmp / name

    def test_an_agent_gets_what_the_ones_before_it_left(self):
        before = [(self.cost("a", 0.10), 0.50), (self.cost("b", 0.75), 1.75)]
        self.assertAlmostEqual(budget.allowed(0.65, before), 0.65 + 0.40 + 1.00)

    def test_what_one_spent_too_much_is_taken_from_what_others_left(self):
        before = [(self.cost("a", 1.80), 1.75), (self.cost("b", 0.40), 0.50)]
        self.assertAlmostEqual(budget.allowed(0.65, before), 0.65 + 0.05)

    def test_never_less_than_its_own_share(self):
        self.assertAlmostEqual(budget.allowed(0.65, [(self.cost("a", 2.0), 1.75)]), 0.65)

    def test_an_unknown_cost_counts_as_the_whole_share(self):
        (self.tmp / "broken").write_text("no json", "utf-8")
        (self.tmp / "list").write_text("[]", "utf-8")
        files = [self.cost("none", None), self.cost("text", "0"), self.cost("minus", -5), self.cost("yes", True)]
        files += [self.tmp / "broken", self.tmp / "list", self.tmp / "missing"]
        self.assertEqual(budget.allowed(0.65, [(file, 1.0) for file in files]), 0.65)

    def test_the_line_hands_the_shares_on(self):
        agent, line = ((FLOWS / name).read_text("utf-8") for name in ("agent.yml", "line.yml"))
        self.assertIn("python3 -m factory.budget --own", agent)
        self.assertIn("BUDGET_USD: ${{ steps.money.outputs.usd }}", agent)
        self.assertEqual(line.count("shares: ${{ needs.intake.outputs.shares }}"), 2)


if __name__ == "__main__":
    unittest.main()
