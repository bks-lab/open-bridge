"""The caps in context-budget.yaml only help while they are tight.

A cap that stays high after its file was cut is room to grow back unnoticed, and single
caps that each rise a little add up. Both are checked on the files CORE ships itself.
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CORE_FILES = (
    "AGENTS.md",
    "kernel/families.yaml",
    "protocols/standing-orders/inbox.md",
    "protocols/standing-orders/security-baseline.md",
)
SLACK = 700             # room for ordinary edits
SUM_OF_CAPS = 23_500    # raise one cap, lower another


def caps() -> dict:
    items = yaml.safe_load((ROOT / "context-budget.yaml").read_text(encoding="utf-8"))["items"]
    return {rel: items[rel]["max_bytes"] for rel in CORE_FILES}


def test_a_cap_follows_its_file_down():
    loose = {rel: (cap, (ROOT / rel).stat().st_size) for rel, cap in caps().items()
             if cap - (ROOT / rel).stat().st_size > SLACK}
    assert not loose, f"lower max_bytes in context-budget.yaml, (cap, size): {loose}"


def test_all_core_caps_together_stay_under_one_sum():
    total = sum(caps().values())
    assert total <= SUM_OF_CAPS, (
        f"the always-loaded CORE files may take {total} bytes, the limit is {SUM_OF_CAPS}: "
        "cut something else instead of raising this")


def test_every_eager_core_order_is_covered():
    eager = {f"protocols/standing-orders/{p.name}"
             for p in (ROOT / "protocols/standing-orders").glob("*.md")
             if not p.name.startswith("_") and p.name != "README.md"
             and "\nload: on-trigger" not in p.read_text(encoding="utf-8").split("\n---", 1)[0]}
    assert eager <= set(CORE_FILES), f"add to CORE_FILES: {eager - set(CORE_FILES)}"
