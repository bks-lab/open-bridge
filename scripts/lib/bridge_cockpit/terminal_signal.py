# SPDX-License-Identifier: MIT
"""A project's signal on the row of its workspace in the terminal: a progress ("2 of 8") and one short status
("waits for you: 1", "stuck: 2"). A signal, not a second overview: the page "Projects" stays the place to look.

- **What** comes from the cards of the page (delegations.py): a project's parts done of those not dropped, the
  questions that wait for the person (its open decisions and questions, a tab of it that asks; with an inbox that did
  not answer, the parts in `decision`), and the parts that hang on a red CI (`stuck`). A finished card shows nothing.
- **Where**: every workspace that holds a tab of the project (`delegations.py` collects them per card, the control tab
  never among them). Several projects in one workspace give one signal: their parts added up, the questions added up,
  and a question that waits for the person wins over a part that is stuck.
- **When**: after each build of the page, only for a workspace whose signal differs from what this cockpit wrote last;
  a workspace that no project holds any more is cleared. What stands where is kept in <state>/signal-shown.json, so a
  restarted cockpit clears what the last one left. A write that failed is tried again after RETRY_S.
- **How**: `workplace.py workspace-signal`, only while the driver names `signal` in its caps; a driver that cannot is
  never asked. The colour of a status is a token of the cockpit's design (design.py): `warning` for what waits, `danger`
  for what is stuck, of the dark palette, since a terminal's sidebar is dark. No focus change, no notification.
- **The switch** (`terminal_signal` of the Features area, helpers; cockpit.projects.signal in the config, on unless
  `false`) acts at once: off clears every workspace it wrote to, a failed clear is retried like any write and keeps
  the tabs watched (tabs.py interval) until nothing stands there; on writes them again.
- **A driver without `signal`** costs nothing: no poll, no write, and a leftover of signal-shown.json is dropped,
  since it can never be cleared through that driver.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable

from . import design
from .store import atomic_write_json, read_json
from .text import TABLES

FILE = "signal.json"                # the switch, set on the settings page on top of the config
SHOWN_FILE = "signal-shown.json"    # what this cockpit wrote where, for the next start
RETRY_S = 60
TIMEOUT_S = 20
WORDS = {code: TABLES[code]["signal"] for code in TABLES}
TONES = {"waits": "warning", "stuck": "danger", "still": "warning"}


def waits_of(card: dict, known: bool) -> int:
    """What of a card waits for the person, counted as the page's number counts it (delegations.state)"""
    # a checked part that only waits for its CI waits for nobody (delegations.py waits_you)
    asks = card.get("asks", 0) if known else sum(p.get("state") == "decision" and p.get("shown") != "ci_wait" for p in card.get("parts") or [])
    return asks or int(bool(card.get("tab_asks")))


def wanted(cards: list[dict], spaces: dict[str, list[str]], known: bool, words: dict) -> dict[str, tuple]:
    """{ws_ref: (progress, label, status, tone)} of every workspace a project that is not finished holds a tab in;
    none where there is nothing to say. `known`: the inbox answered"""
    sums: dict[str, dict] = {}
    for card in cards:
        if card.get("band") == "finished":
            continue
        for ws in spaces.get(card.get("key"), ()):
            at = sums.setdefault(ws, {"done": 0, "total": 0, "count": 0, "waits": 0, "stuck": 0, "still": 0})
            if card.get("total"):
                at["done"] += card.get("done", 0)
                at["total"] += card["total"]
                at["count"] += 1
            at["waits"] += waits_of(card, known)
            at["stuck"] += sum(p.get("shown") == "stuck" for p in card.get("parts") or [])
            at["still"] += int(bool(card.get("still") or card.get("gone")))
    out = {}
    for ws, at in sums.items():
        progress = label = status = tone = None
        if at["total"]:
            progress = round(at["done"] / at["total"], 3)
            label = words["progress" if at["count"] == 1 else "progress_many"].format(**at)
        for kind in ("waits", "stuck", "still"):         # what waits for the person wins
            if at[kind]:
                status, tone = words[kind].format(n=at[kind]), TONES[kind]
                break
        if progress is not None or status:
            out[ws] = (progress, label, status, tone)
    return out


class TerminalSignal:
    def __init__(self, app: Any):
        self.app = app
        self.path = Path(app.state_dir) / FILE
        self.shown_path = Path(app.state_dir) / SHOWN_FILE
        self.lock = threading.Lock()
        self.shown: dict[str, list] = self.read_shown()     # ws_ref -> [progress, label, status, tone] written there
        self.target: dict[str, list] = {}                   # what should stand where now
        self.failed: dict[str, tuple] = {}                  # ws_ref -> (what was tried, when) of a write that failed
        self.last: tuple | None = None                      # the cards, spaces and inbox of the last build
        self.busy = False
        self.can: bool | None = None                        # whether the driver names `signal`, None until it answered
        self.caps_failed: float | None = None               # when a caps read last gave no answer

    def start_thread(self, run: Callable[[], None]) -> None:
        threading.Thread(target=run, name="bridge-cockpit-signal", daemon=True).start()

    # ------------------------------------------------------------ the switch (a store of the Features area)

    def defaults(self) -> dict:
        return {"enabled": getattr(self.app.cfg, "projects_signal", True) is not False}

    def overrides(self) -> dict:
        data = read_json(self.path)
        return {"enabled": data["enabled"]} if isinstance(data, dict) and isinstance(data.get("enabled"), bool) else {}

    def settings(self) -> dict:
        return {**self.defaults(), **self.overrides()}

    def save(self, change: dict) -> None:
        if not isinstance(change, dict) or set(change) != {"enabled"} or not isinstance(change["enabled"], bool):
            raise ValueError("the signal takes only enabled: true or false")
        with self.lock:
            if change["enabled"] == self.defaults()["enabled"]:
                self.path.unlink(missing_ok=True)
            else:
                atomic_write_json(self.path, change)
            self.failed = {}
        self.refresh()

    # ------------------------------------------------------------ what stands where

    def watching(self) -> bool:
        """Whether the tabs are polled without a page: something stands in the terminal (also with the switch off, until
        its clear went through), or should while the switch is on; never for a driver that cannot show it"""
        with self.lock:
            if self.can is False:
                return False
            return bool(self.shown) or (bool(self.target) and self.settings()["enabled"])

    def read_shown(self) -> dict:
        data = read_json(self.shown_path)
        return {k: list(v) for k, v in data.items() if isinstance(k, str) and isinstance(v, list) and len(v) == 4} \
            if isinstance(data, dict) else {}

    def show(self, cards: list[dict], spaces: dict[str, list[str]], known: bool) -> None:
        """After a build of the page: what should stand where, and the writes for what differs"""
        with self.lock:
            self.last = (cards, spaces, known)
        self.refresh()

    def refresh(self) -> None:
        with self.lock:
            cards, spaces, known = self.last or ([], {}, True)
            on = self.settings()["enabled"]
            lang = "de" if str(getattr(self.app.cfg, "language", "en") or "en").startswith("de") else "en"
            self.target = {k: list(v) for k, v in wanted(cards, spaces, known, WORDS[lang]).items()} if on else {}
            # what the driver can is learned as soon as something stands or should, before any diff: a driver without
            # `signal` then costs nothing from the start; a caps read that did not answer is tried again after RETRY_S
            now = self.app.clock()
            if self.can is None and self.caps_failed is not None and 0 <= now - self.caps_failed < RETRY_S * 1000:
                return
            if not (self.unlearned() or self.todo()) or self.busy:
                return
            self.busy = True
        self.start_thread(self.work)

    def unlearned(self) -> bool:
        """Whether the driver has to be asked what it can before anything else; under the lock"""
        return self.can is None and bool(self.shown or self.target)

    def todo(self) -> dict[str, list | None]:
        """ws_ref -> what to write there (None: clear), without a write that failed a moment ago; under the lock"""
        now = self.app.clock()
        out: dict[str, list | None] = {}
        for ws in set(self.target) | set(self.shown):
            want = self.target.get(ws)
            if want == self.shown.get(ws):
                continue
            tried = self.failed.get(ws)
            if tried and tried[0] == want and 0 <= now - tried[1] < RETRY_S * 1000:
                continue
            out[ws] = want
        return out

    def work(self) -> None:
        done = False
        try:
            while True:
                with self.lock:
                    todo, learn = self.todo(), self.unlearned()
                    if not todo and not learn:      # under the same lock as busy: a refresh meanwhile starts its own
                        self.busy, done = False, True
                        return
                # asked when something stands or should and that is not known, or there is something to write
                caps = self.app.driver_caps_known()
                if caps is None:            # no answer: unknown, nothing dropped, asked again after RETRY_S
                    with self.lock:
                        self.caps_failed, self.busy, done = self.app.clock(), False, True
                    return
                self.can, self.caps_failed = "signal" in caps, None
                if not self.can:
                    # it can never be cleared through this driver: dropped, so nothing is polled for it
                    with self.lock:
                        dropped, self.shown = bool(self.shown), {}
                        self.busy, done = False, True
                    if dropped:
                        atomic_write_json(self.shown_path, {})
                    return
                if not todo:
                    continue
                colors = design.palette(design.front_matter(design.design_file(self.app.root)))["dark"]
                for ws, want in sorted(todo.items()):
                    code = self.write(ws, want, colors)
                    with self.lock:
                        if code == 0 or (code == 2 and want is None):    # 2 for a clear: the workspace is gone
                            self.failed.pop(ws, None)
                            if want is None:
                                self.shown.pop(ws, None)
                            else:
                                self.shown[ws] = want
                        else:
                            self.failed[ws] = (want, self.app.clock())
                with self.lock:
                    shown = dict(self.shown)
                try:
                    atomic_write_json(self.shown_path, shown)
                except OSError as exc:
                    self.app.log_error(f"signal: {exc!r}")
        except Exception as exc:  # noqa: BLE001 - the signal is an extra, never a reason for the page to stop
            self.app.log_error(f"signal: {exc!r}")
        finally:
            if not done:
                with self.lock:
                    self.busy = False

    def write(self, ws: str, want: list | None, colors: dict) -> int:
        if want is None:
            args = ["--clear"]
        else:
            progress, label, status, tone = want
            args = [*([f"--progress={progress:g}"] if progress is not None else []), *([f"--label={label}"] if label else []),
                    *([f"--status={status}"] if status else []), *([f"--color={colors[tone]}"] if status and tone in colors else [])]
        run = self.app.run(self.app.workplace("workspace-signal", ws, *args), TIMEOUT_S)
        return run.code
