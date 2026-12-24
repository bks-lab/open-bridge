# SPDX-License-Identifier: MIT
"""The maintenance orders and the example declaration that puts one on a schedule.

An order runs with nobody to ask, so what would be a slip in a document is a
right somebody has at night. Three things are held here: every order carries the
same limits word for word, each stays short enough to be a whole prompt, and the
one declaration people will copy passes both gates and hands out nothing wide.
"""

import re
import unittest
from pathlib import Path

import yaml

from tests.conftest import MachineGuard, mod

model = mod("engine.model")

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
ORDERS = SKILL / "assets" / "maintenance"
EXAMPLE = REPO / "examples/portfolio/workflow/workloads/maintenance-docs-drift.yaml"
NAMES = ("ci-time", "dead-code", "docs-drift", "flaky-tests")
FILL_IN = ("Repository", "Clone", "Bridge", "May push", "Findings to", "Commands")
MAX_LINES = 45


def limits(text: str) -> str:
    return text.split("## Limits\n", 1)[1].split("\n## ", 1)[0]


def flag(argv: list, name: str) -> str:
    return argv[argv.index(name) + 1]


class TheOrders(MachineGuard):
    def texts(self):
        return {p.stem: p.read_text(encoding="utf-8") for p in ORDERS.glob("*.md")}

    def test_there_are_these_four(self):
        self.assertEqual(tuple(sorted(self.texts())), NAMES)

    def test_each_is_short_enough_to_be_a_whole_prompt(self):
        for name, text in self.texts().items():
            self.assertLessEqual(len([line for line in text.splitlines() if line.strip()]), MAX_LINES, name)

    def test_the_limits_are_the_same_word_for_word(self):
        self.assertEqual(len({limits(t) for t in self.texts().values()}), 1)

    def test_each_asks_for_the_same_values_and_names_its_own_branch(self):
        for name, text in self.texts().items():
            for key in FILL_IN:
                self.assertRegex(text, rf"(?m)^{key}: <", f"{name}: {key}")
            self.assertIn(f"Branch: maintenance/{name}\n", text)

    def test_the_skill_names_every_order(self):
        skill = (SKILL / "references" / "maintenance.md").read_text(encoding="utf-8")
        for name in NAMES:
            self.assertIn(f"assets/maintenance/{name}.md", skill)


class TheExample(MachineGuard):
    def setUp(self):
        super().setUp()
        self.raw = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
        self.argv = self.raw["execution"]["command"]

    def test_it_passes_the_hand_written_gate(self):
        # The schema gate is scripts/tests/test_examples_schema.py, by glob.
        self.assertEqual(model.validate(self.raw, source=EXAMPLE.name), [])

    def test_it_names_an_order_that_exists(self):
        order = re.search(r"skills/workload/assets/maintenance/[a-z-]+\.md", flag(self.argv, "-p"))
        self.assertTrue((REPO / order.group(0)).is_file())

    def test_the_prompt_fills_in_every_value(self):
        prompt = flag(self.argv, "-p")
        for key in FILL_IN:
            self.assertIn(f"{key}: ", prompt)

    def test_the_run_is_told_exactly_the_commands_it_is_allowed(self):
        # It cannot see its own list. In the first real run a guess was refused,
        # and a refused step ends the run: nothing was looked at.
        told = flag(self.argv, "-p").split("Commands: ", 1)[1].split(". Branch: ", 1)[0]
        allowed = re.findall(r"Bash\(([^)]*)\)", flag(self.argv, "--allowedTools"))
        self.assertEqual(told.split("; "), allowed)

    def test_a_backend_can_carry_it(self):
        # `validate` accepts a recurrence that `provision` then refuses (FREQ=MONTHLY).
        workload = model.load_declaration(EXAMPLE)
        ctx = mod("engine.backends.base").RenderContext(
            uid="1000", home="/home/sam", stamp_dir="/home/sam/.bridge/workloads",
            dispatcher_registry=None, host_timezone=workload.schedule.timezone)
        for runtime in ("systemd", "launchd", "cron"):
            backend = mod("engine.backends").get_backend(runtime)
            files = backend.render(workload, None, ctx).files
            self.assertIn("dontAsk", "".join(str(f.content) for f in files), runtime)

    def test_it_names_model_and_budget_and_nobody_answers_a_prompt(self):
        self.assertTrue(flag(self.argv, "--model"))
        self.assertGreater(float(flag(self.argv, "--max-budget-usd")), 0)
        self.assertEqual(flag(self.argv, "--permission-mode"), "dontAsk")
        self.assertFalse([a for a in self.argv if "skip-permissions" in a or a == "bypassPermissions"])

    def test_it_allows_no_general_shell_no_merge_and_one_exact_push(self):
        tools = re.findall(r"[A-Za-z]+(?:\([^)]*\))?", flag(self.argv, "--allowedTools"))
        self.assertNotIn("Bash", tools)
        for wide in ("Bash(*)", "Bash(git *)", "Bash(gh *)", "Bash(python3 *)", "Bash(bash *)", "Bash(gh api *)"):
            self.assertNotIn(wide, tools)
        self.assertFalse([t for t in tools if "merge" in t])
        # `maintenance/x*` would also match `maintenance/x:main`.
        self.assertEqual([t for t in tools if "push" in t],
                         ["Bash(git push -u origin maintenance/docs-drift)"])


if __name__ == "__main__":
    unittest.main()
