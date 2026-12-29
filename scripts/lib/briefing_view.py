# SPDX-License-Identifier: MIT
"""How a briefing is shown: the `view:` block of a briefing profile.

A profile's sections say where the data comes from; this module decides what the
reader sees. Four styles, chosen per profile (`view.style`) or once on the command
line (`briefing.py render --style <style>`):

  sources  one block per section, in profile order: the briefing as it always was
  triage   every row sorted by who is on the move and when: do (you, today), plan
           (you, no day yet), delegate (the Bridge), waiting (anyone else); a thing
           two sources carry is shown once; housekeeping goes last
  brevity  the bottom line, then the top three with why each matters
  plan     the day: your rows laid into the free gaps of today's calendar, what
           the Bridge does meanwhile, and when the day ends

Which bucket a row lands in follows fixed rules (docs/briefings.md § Views), so the
shape never depends on which agent renders it. A section can force its bucket
(`bucket:`), `mutes:` hide rows a person said they never want again, and every word
the reader sees can be relabelled (`view.labels`, bucket titles). Contract:
scripts/tests/test_briefing_view.py.
"""
from __future__ import annotations

import datetime as dt
import re
import string
import textwrap
import urllib.parse
from pathlib import Path

try:
    from lib import answers
    from lib.inbox_verbs import art_of_kind
except ImportError:  # loaded by path (briefing.py, the tests) with scripts/ not on the path
    import importlib.util as _ilu
    import sys as _sys

    def _sibling(name: str):
        if name in _sys.modules:
            return _sys.modules[name]
        spec = _ilu.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
        assert spec is not None and spec.loader is not None
        module = _ilu.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    art_of_kind = _sibling("inbox_verbs").art_of_kind
    answers = _sibling("answers")

STYLES = ("sources", "triage", "brevity", "plan", "report", "calm")
BUCKETS = ("do", "plan", "delegate", "waiting")
# a bucket an older profile may still list: accepted, and its rows stand in the four (a long-resting task in its own
# bucket, marked "resting for N days")
LEGACY_BUCKETS = ("drop",)
VIEW_KEYS = {"style", "headline", "dayline", "agenda", "overview", "report", "since_last", "lookahead_days", "max_items", "answer_keys", "hygiene", "color",
             "width", "labels", "buckets", "plan", "pages", "page_rest", "page_skip", "marks", "off_days", "rest",
             "collections", "github"}
# view.rest (docs/briefings.md, "Rest: name an inbox point once"): what wakes a resting inbox point, and its keys
REST_WAKE = ("due", "changed", "back", "now")
REST_KEYS = {"wake", "overdue_days", "tidy_days", "keep", "lift", "announce_max"}
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MARK_KEYS = {"label", "match", "color"}
# view.collections (docs/briefings.md, "Collections: tick off at once"): rows that leave their bucket for one line
COLLECTION_KEYS = {"title", "match", "propose"}
COLLECTION_MATCH = {"section", "bucket", "kind", "title", "from", "announce"}
COLLECTION_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# view.github: what is assigned to you on GitHub in one block, and where to start
GITHUB_KEYS = {"sections", "start"}
GITHUB_STARTS = ("review_requested", "review", "in_progress", "ready", "new")
MARK_COLORS = ("red", "green", "yellow", "blue", "magenta", "cyan", "gray", "white")
# Where a mark looks: the row's own words and what names its source, never a body.
MARK_FIELDS = ("id", "project", "url", "task", "context", "area", "repo", "labels")   # never `tracker`: the source's name
# `options` is accepted for older profiles and ignored: every bucket takes the same four answers (lib/answers.py)
BUCKET_KEYS = {"id", "title", "options", "nudge_after_days"}
DEFAULT_BUCKETS = {
    "do": {"title": "Do (you, today)"},
    "plan": {"title": "Plan"},
    "delegate": {"title": "I'll do"},
    "waiting": {"title": "Waiting on others", "nudge_after_days": 7},
}
BUCKET_TITLES = {
    "en": {b: c["title"] for b, c in DEFAULT_BUCKETS.items()},
    "de": {"do": "Tun", "plan": "Planen", "delegate": "Mache ich", "waiting": "Wartet auf andere"},
}
LABELS = {
    # the headline counts the asks (asks_you); what else stands in Do (reports, ideas) is counted apart
    "yours_today": "{n} asks for you today",
    "yours_today_one": "{n} ask for you today",
    # a line that took in asks filed about it ("ask about this row") says how many it carries
    "also_asked": "+{n} questions",
    "also_asked_one": "+{n} question",
    "do_reports": "{n} reports",
    "do_reports_one": "{n} report",
    "free_until": "free until {time}",
    "free_rest": "free for the rest of the day",
    "busy_until": "in {title} until {time}",
    "next_date": "coming up: {when} {title}",
    "since": "since {time}: {new} new, {changed} changed",
    "today": "today",
    "tomorrow": "tomorrow",
    "due": "due {when}",
    "back_on": "back on {date}",
    "only_you": "only you",
    "collides": "collides with the calendar",
    "collides_with": "collides with “{event}” {start} to {end}",
    "waiting_days": "waiting {n} days",
    "look_again": "look again {when}",
    "with": "with {who}",
    "task": "task {slug}",
    "next_step": "next: {what}",
    "waiting_for": "Waiting for: {title}",
    "new": "new",
    "housekeeping": "Housekeeping",
    "no_next": "{n} task(s) without a next step: {slugs}",
    "muted": "{n} muted",
    "settled": "{n} settled in the cockpit",
    "hidden": "{n} hidden (bucket not shown: {ids})",
    "error": "{title} failed: {reason}",
    "workplace": "Tabs: {n} proposed ({new} new, {resume} to resume, {open} already open). Open them?",
    "tab_asks": "Agent tab asks: {name}",
    "off_day": "Off today: {n} more wait for the next working day",
    "collapsed": "Not listed one by one: {items}",
    "status_rows": "{n} → {rows}",
    "calm_title": "{weekday}, {day} {month}",
    "weekdays": "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday",
    "months": "January,February,March,April,May,June,July,August,September,October,November,December",
    "calm_summary": "{n} for you today, {w} waiting on others.",
    "calm_off": "A free day.",
    "calm_failed": "Not reachable: {items}",
    "calm_today": "Today",
    "calm_next": "Next days",
    "calm_waiting": "Waiting on others",
    "calm_delegate": "I'll do it if you want",
    "calm_until": "Until {date}: ",
    "calm_until_short": "until {date}",
    "calm_rest": "{n} more in the cockpit.",
    "calm_rest_off": "{n} more wait for the next working day.",
    "calm_answer": "Answer with a number and a word, e.g. “{n} do” or “{n} later monday”.",
    "coll_title": "Tick off at once",
    "coll_line": "**{letter}** {title}: {n} (no. {numbers}), proposal: {propose}",
    "coll_answer": "A whole collection with its letter: “{letter} {propose}”, with exceptions “{letter} {propose} except {nr}”.",
    "github_title": "GitHub",
    "github_assigned": "{n} issues assigned to you. On boards: {states}",
    "github_more": "{unboarded} of them on no board · {prs} own pull requests open · {requested} reviews asked of you",
    "github_boards": "Most on: {items}",
    "github_start": "Start with: {title}, {reason}.",
    "github_why_review_requested": "someone waits for your review",
    "github_why_review": "waits for your acceptance for {days} days",
    "github_why_in_progress": "started, finish it first",
    "github_why_ready": "ready and next in line",
    "github_why_new": "the oldest new one",
    # every numbered row takes the same four answers (lib/answers.py): one line says them, below the buckets
    "answer_legend": "Answer with a number and a word: {words}",
    # a task nobody touched for a while (advice quiet) stays in its own bucket and says so
    "resting": "resting for {n} days",
    "running": "running",
    "resting_one": "resting for {n} day",
    # out of sight, only counted below the buckets: put off to a day, on the watch list, done or obsolete today
    "aside": "Out of sight: {items}",
    "aside_later": "later {n}",
    "aside_list": "watch list {n}",
    "aside_done_today": "done today {n}",
    "more": "+{n} more",
    "end": "That's all for today.",
    "why": "why",
    "meanwhile": "Meanwhile I do",
    "later": "Later",
    "shutdown": "Day ends {time}",
    "activity_title": "Activity ({days} days)",
    "commits": "{n} commits",
    "boards_title": "Boards",
    "st_new": "new",
    "st_ready": "ready",
    "st_in_progress": "in progress",
    "st_review": "review",
    "st_blocked": "blocked",
    "capped": "(first {n} cards)",
    "repos_skipped": "{n} repositories not readable: {names}",
    "untasked": "{title}: assigned to you without a task: {n}",
    "agenda_title": "Calendar",
    "clashes": "overlaps {title}",
    "clash_row": "{first} and {second} overlap ({when})",
    "parallel": "alongside {title}",
    "info_tag": "info",
    "tag_calendar": "Calendar",
    "step_prepare": "Prepare",
    "prepare_head": "Prepare me for the appointment \u201c{title}\u201d on {when}.",
    "prepare_place": "Place",
    "prepare_people": "With",
    "prepare_tail": ("Look through this Bridge for what bears on it: tasks, inbox, the work log, earlier meeting "
                     "notes, mails and issues that name the title or the people. Then give me a short brief: what "
                     "it is about, what is open, what I should bring or decide. Read only, send nothing."),
    # a GitHub row's steps (briefing.py tracker_steps): each starts an agent tab, none acts on GitHub by itself
    "stale": "the source did not answer, last rows shown",
    "stale_until": "GitHub limit reached, not asked until {until}, last rows shown",
    "stale_refreshing": "last rows, being refreshed",
    # a calendar whose live call lacked Calendar access (briefing.py CalendarAccess)
    "calendar_no_access": ("Calendar access is missing for the calling app. Allow it under System Settings > "
                           "Privacy & Security > Calendars (full access), then run again."),
    "calendar_stale": "Showing the earlier fetch, as of {time}.",
    "gh_draft": "draft",
    "gh_task": "task {slug}",
    "gh_step_analyze": "Analyse",
    "gh_step_implement": "Implement",
    "gh_step_review": "Review the PR",
    "gh_step_adopt": "Make it a task",
    "gh_step_sync": "Sync status",
    "gh_step_remind": "Remind",
    "gh_head": "GitHub {type} {id}: {title}",
    "gh_type_issue": "issue",
    "gh_type_pr": "pull request",
    "gh_type_draft": "draft card",
    "gh_fact_link": "Link",
    "gh_fact_status": "Status",
    "gh_fact_board": "Board",
    "gh_fact_config": "Board config",
    "gh_fact_task": "Task of this Bridge",
    "gh_fact_prs": "Pull requests that close it",
    "gh_fact_note": "Note",
    "gh_fact_assignee": "Assigned to",
    "gh_do_analyze": ("Read it with its comments (gh issue view or gh pr view with --comments), the board config and the "
                      "code it touches. Answer here: what is asked, what is unclear, and a plan in a few steps. Change "
                      "nothing on GitHub; offer a comment as a draft and post it only after a yes."),
    "gh_do_implement": ("Implement it. First read the repository's AGENTS.md or CLAUDE.md and its branch model, and check "
                        "whether a task of this Bridge already covers it. Work on a feature branch, tests first. Board "
                        "fields only through the github-projects-manager skill with the values of the board config: In "
                        "Progress when you start, In Review once a draft pull request that closes the issue is open. Never "
                        "merge and never push to the default branch: that stays with the person."),
    "gh_do_review": ("Review the pull request (a code review skill if you have one, else gh pr diff): correctness first, "
                     "then tests and fit. Prepare the findings as a pending review with inline comments and submit it "
                     "only after a yes."),
    "gh_do_adopt": ("Make this a task of this Bridge. First look in work/tasks/ and work/streams/ for one that already "
                    "fits; else create it from the template (rules/task-management-workflow.md) with sync.github naming "
                    "the repository, the issue number and the board. Change nothing on GitHub."),
    # a draft card has no issue, no number and no URL; its text may be private, so it stays where it is
    "gh_do_analyze_draft": ("This is a draft card on the board, not an issue: there is no number and no link. Read its "
                            "text on the board (gh project item-list with the board's number and owner, the card with "
                            "this project item id) and the board config. Answer here: what is asked, what is unclear, "
                            "and a plan in a few steps. Change nothing on GitHub and do not turn the card into an issue: "
                            "its text may be meant to stay private."),
    "gh_do_adopt_draft": ("Make this draft card a task of this Bridge. First look in work/tasks/ and work/streams/ for one "
                          "that already fits; else create it from the template (rules/task-management-workflow.md) and "
                          "name the board and this project item id in it, since there is no issue to sync. Keep the "
                          "card's text out of anything that leaves this machine. Change nothing on GitHub."),
    "gh_do_sync": ("Compare the board status, the state of the issue or pull request and the task of this Bridge "
                   "(python3 scripts/tracker-sync.py diff, the tracker-sync skill). List what differs and propose the "
                   "change on each side; apply a board change only through the github-projects-manager skill and only "
                   "after a yes."),
    "gh_do_remind": ("Write a short, friendly reminder to the person it is assigned to: what is open, what is needed from "
                     "them, by when if a date is known, in the language the issue is written in. The click on Remind "
                     "releases exactly this one GitHub comment that mentions them: post it right away (gh issue comment, "
                     "on a pull request gh pr comment, text from a file), without asking again. Then put the comment's "
                     "link on the inbox item (python3 scripts/inbox.py note) and close it. Anything else, a mail or chat "
                     "only as a draft through this Bridge's drafting skill. If posting is refused, note the text and the "
                     "reason on the inbox item instead, so the cockpit shows it."),
    "all_clear": "{title}: all clear",
    "owed": "Not in this profile, still yours to run: {streams} (briefing.py owed)",
    "overview_file": "Boards and activity: {path}",
    "report_title": "Briefing {date}",
    "lage": "Status",
    "first_title": "First",
    "bucket_more": "+{n} more",
    "col_when": "When",
    "col_what": "What",
    "col_note": "Note",
    "col_board": "Board",
    "col_repo": "Repository",
    "col_branch": "Branch",
    "col_days": "{days} days",
    "col_commits": "Commits",
    "page_status": "Status",
    "page_dates": "Dates",
    "page_trackers": "Trackers",
    "page_today": "What happened today",
    "page_more": "More",
    "page_empty": "nothing",
    "page_work": "Work",
    "section_inbox": "Inbox",
    "section_runs_on": "Runs on",
    "section_tasks": "Tasks",
    "section_next_up": "Next up",
    "section_advise": "Hints",
    "section_calendar": "Calendar",
    "section_activity": "Activity",
    "section_workplace": "Workplace",
    # the cockpit's Setup page (briefing.py collect --setup, scripts/bridge-setup.py)
    "page_cockpit-block": "Briefing",
    "page_cockpit-log": "Log",
    "page_cockpit-rooms": "Data Rooms",
    "section_cockpit_block": "Go through",
    "cockpit_block_empty": "Nothing to go through today",
    "cockpit_log_empty": "No log row yet",
    "page_setup": "Setup",
    "section_setup_checks": "What keeps the cockpit from working well",
    "section_setup_available": "Can be switched on",
    "section_setup_on": "Switched on",
    "setup_work_off": "Task management is off",
    "setup_work_off_detail": ("The work pages stay empty and Claude remembers nothing between sessions. Set "
                              "work.enabled: true in bridge-config.yaml."),
    "setup_no_driver": "Let AI do it starts nothing: no terminal driver",
    "setup_no_driver_detail": ("Agent tabs open through the terminal driver. Set workplace.driver in bridge-config.yaml "
                               "(cmux or tmux, docs/workplace.md)."),
    "setup_no_runner": "No machine is named to run inbox approvals",
    "setup_no_runner_detail": ("A yes given on the page runs only at the next python3 scripts/inbox.py run, on the "
                               "machine named in inbox.runner; without the key every machine that calls it runs the "
                               "approved actions. Name the one machine as inbox.runner in bridge-config.yaml and run "
                               "inbox.py run there on a schedule (docs/inbox.md, Two machines, one inbox)."),
    "setup_builtin_profile": "Only the built-in briefing profile",
    "setup_builtin_profile_detail": ("The pages follow each section's kind and show only what the built-in profile "
                                     "collects. Copy workflow/briefings/_template.yaml to workflow/briefings/<id>.yaml "
                                     "and make it yours (docs/bridge-cockpit.md section 8)."),
    "setup_placeholder": "{profile}: the template's {value} is still in it",
    "setup_placeholder_detail": ("workflow/briefings/{profile}.yaml, {where}: {value} comes from the template, so this "
                                 "part finds nothing and reports no error. Put in your own value."),
    "setup_gh_missing": "GitHub is on, but the gh CLI is not installed",
    "setup_gh_missing_detail": "The GitHub sections cannot ask anything. Install the GitHub CLI gh, then run gh auth login.",
    "setup_gh_signed_out": "GitHub is on, but gh is not signed in",
    "setup_gh_signed_out_detail": "The GitHub sections fail until gh has a login. Run gh auth login in a terminal.",
    "setup_config": "A cockpit key does not work as written",
    "setup_config_detail": "{warning}. Fix it in the cockpit: block of bridge-config.yaml (docs/bridge-cockpit.md section 1).",
    "setup_provider_gap": "{service} cannot run on {provider}",
    "setup_provider_gap_detail": ("workflow/ai-services/{service}.yaml chooses {provider}, but this service runs only on "
                                  "{supported}, so it stays off. Let AI do it adapts the service to {provider}, tests it "
                                  "and proposes the change to open-bridge (docs/ai-services.md, A service your provider "
                                  "cannot run)."),
    "setup_ai_config_invalid": "The AI service file of {service} cannot be used",
    "setup_ai_config_invalid_detail": ("workflow/ai-services/{service}.yaml: {error}, so {service} stays off. Fix the "
                                       "file against workflow/ai-services/_schema.yaml, or remove it to run on Claude "
                                       "(docs/ai-services.md)."),
    "setup_slow_yaml": "The YAML package of this Python is the slow one",
    "setup_slow_yaml_detail": ("{python} has PyYAML without libyaml, so every refresh reads the {items} inbox items several "
                               "times slower than it could. Install libyaml, then build PyYAML again with it "
                               "(docs/inbox.md, A slow inbox)."),
    "setup_config_error": "The cockpit: block of bridge-config.yaml is invalid",
    "setup_config_error_detail": "{error}",
    "setup_activate": "{when} Switch it on: {command}",
    "setup_deferred": "Put off until {date}. {when} Switch it on: {command}",
    "setup_later": "Ask again in 30 days",
    "setup_silence": "Not for me",
    "until": "until {time}",
    "commits_today": "{n} today",
    # view.rest: an inbox point is named once (the announce block after Do), then rests until a reason wakes it
    "announce_title": "New, for your information",
    "asleep_line": "{n} resting without a reason (oldest {days} days), in the cockpit",
    "tidy_line": "{n} untouched for over {days} days: obsolete? (briefing.py tidy)",
    "rest_begins": "Rest begins: {n} points rest from now on",
}
# The same words in German (rules/language-policy.md section 3: one table per language, identical keys,
# English the default and the fallback). The language is bridge-config.yaml language.conversation; a
# profile's own `view.labels` still win over both.
LABELS_DE = {
    "yours_today": "{n} Fragen an dich heute",
    "yours_today_one": "{n} Frage an dich heute",
    "also_asked": "+{n} Fragen",
    "also_asked_one": "+{n} Frage",
    "do_reports": "{n} Meldungen",
    "do_reports_one": "{n} Meldung",
    "free_until": "frei bis {time}",
    "free_rest": "frei für den Rest des Tages",
    "busy_until": "in {title} bis {time}",
    "next_date": "demnächst: {when} {title}",
    "since": "seit {time}: {new} neu, {changed} geändert",
    "today": "heute",
    "tomorrow": "morgen",
    "due": "fällig {when}",
    "back_on": "zurück am {date}",
    "only_you": "nur du",
    "collides": "kollidiert mit dem Kalender",
    "collides_with": "kollidiert mit „{event}“ {start} bis {end}",
    "waiting_days": "wartet seit {n} Tagen",
    "look_again": "nachsehen {when}",
    "with": "bei {who}",
    "task": "Aufgabe {slug}",
    "next_step": "nächster Schritt: {what}",
    "waiting_for": "Wartet auf: {title}",
    "new": "neu",
    "housekeeping": "Pflege",
    "no_next": "{n} Aufgaben ohne nächsten Schritt: {slugs}",
    "muted": "{n} stummgeschaltet",
    "settled": "{n} im Cockpit erledigt oder zurückgestellt",
    "hidden": "{n} ausgeblendet (Fach nicht gezeigt: {ids})",
    "error": "{title} fehlgeschlagen: {reason}",
    "workplace": "Tabs: {n} vorgeschlagen ({new} neu, {resume} fortsetzen, {open} schon offen). Öffnen?",
    "tab_asks": "Agent-Tab fragt: {name}",
    "off_day": "Heute frei: {n} weitere warten auf den nächsten Arbeitstag",
    "collapsed": "Nicht einzeln aufgeführt: {items}",
    "status_rows": "{n} → {rows}",
    "calm_title": "{weekday}, {day}. {month}",
    "weekdays": "Montag,Dienstag,Mittwoch,Donnerstag,Freitag,Samstag,Sonntag",
    "months": "Januar,Februar,März,April,Mai,Juni,Juli,August,September,Oktober,November,Dezember",
    "calm_summary": "{n} für dich heute, {w} warten auf andere.",
    "calm_off": "Heute frei.",
    "calm_failed": "Nicht erreichbar: {items}",
    "calm_today": "Heute",
    "calm_next": "Nächste Tage",
    "calm_waiting": "Wartet auf andere",
    "calm_delegate": "Mache ich, wenn du willst",
    "calm_until": "Bis {date}: ",
    "calm_until_short": "bis {date}",
    "calm_rest": "{n} weitere im Cockpit.",
    "calm_rest_off": "{n} weitere warten auf den nächsten Arbeitstag.",
    "calm_answer": "Antwort mit Nummer und Wort, z. B. „{n} mach“ oder „{n} später montag“.",
    "coll_title": "Auf einmal abhaken",
    "coll_line": "**{letter}** {title}: {n} (Nr. {numbers}), Vorschlag: {propose}",
    "coll_answer": "Ein Fach auf einmal mit seinem Buchstaben: „{letter} {propose}“, mit Ausnahmen „{letter} {propose} außer {nr}“.",
    "github_title": "GitHub",
    "github_assigned": "{n} Issues dir zugewiesen. Auf Boards: {states}",
    "github_more": "{unboarded} davon ohne Board · {prs} eigene PRs offen · {requested} Reviews für dich angefragt",
    "github_boards": "Am meisten auf: {items}",
    "github_start": "Beginne mit: {title}, {reason}.",
    "github_why_review_requested": "jemand wartet auf dein Review",
    "github_why_review": "wartet seit {days} Tagen auf deine Abnahme",
    "github_why_in_progress": "angefangen, erst fertig machen",
    "github_why_ready": "bereit und als Nächstes dran",
    "github_why_new": "der älteste neue",
    "answer_legend": "Antwort mit Nummer und Wort: {words}",
    "resting": "ruht seit {n} Tagen",
    "running": "läuft",
    "resting_one": "ruht seit {n} Tag",
    "aside": "Außer Sicht: {items}",
    "aside_later": "später {n}",
    "aside_list": "Merkliste {n}",
    "aside_done_today": "fertig heute {n}",
    "more": "+{n} weitere",
    "end": "Das war's für heute.",
    "why": "warum",
    "meanwhile": "Parallel mache ich",
    "later": "Später",
    "shutdown": "Feierabend {time}",
    "activity_title": "Aktivität ({days} Tage)",
    "commits": "{n} Commits",
    "boards_title": "Boards",
    "st_new": "neu",
    "st_ready": "bereit",
    "st_in_progress": "in Arbeit",
    "st_review": "Review",
    "st_blocked": "blockiert",
    "capped": "(erste {n} Karten)",
    "repos_skipped": "{n} Repos nicht lesbar: {names}",
    "untasked": "{title}: dir zugewiesen, ohne Aufgabe: {n}",
    "agenda_title": "Termine",
    "clashes": "überschneidet sich mit {title}",
    "clash_row": "{first} und {second} überschneiden sich ({when})",
    "parallel": "parallel zu {title}",
    "info_tag": "Info",
    "tag_calendar": "Kalender",
    "step_prepare": "Vorbereiten",
    "prepare_head": "Bereite mich auf den Termin \u201e{title}\u201c am {when} vor.",
    "prepare_place": "Ort",
    "prepare_people": "Mit",
    "prepare_tail": ("Such in dieser Bridge, was dazu gehört: Aufgaben, Posteingang, Arbeitslog, frühere Protokolle, "
                     "Mails und Issues, die den Titel oder die Personen nennen. Gib mir dann eine kurze Vorbereitung: "
                     "worum es geht, was offen ist, was ich mitbringen oder entscheiden sollte. Nur lesen, nichts senden."),
    "stale": "Quelle antwortet nicht, letzter Stand",
    "stale_until": "GitHub-Kontingent erschöpft, Abfrage erst ab {until}, letzter Stand",
    "stale_refreshing": "letzter Stand, wird gerade aktualisiert",
    "calendar_no_access": ("Dem aufrufenden Programm fehlt der Zugriff auf den Kalender. Unter Systemeinstellungen > "
                           "Datenschutz & Sicherheit > Kalender den vollen Zugriff erlauben, dann erneut abrufen."),
    "calendar_stale": "Zeigt den früheren Abruf, Stand {time}.",
    "gh_draft": "Entwurf",
    "gh_task": "Aufgabe {slug}",
    "gh_step_analyze": "Analysieren",
    "gh_step_implement": "Umsetzen",
    "gh_step_review": "PR prüfen",
    "gh_step_adopt": "Als Aufgabe",
    "gh_step_sync": "Status abgleichen",
    "gh_step_remind": "Erinnern",
    "gh_head": "GitHub-{type} {id}: {title}",
    "gh_type_issue": "Issue",
    "gh_type_pr": "Pull Request",
    "gh_type_draft": "Entwurfskarte",
    "gh_fact_link": "Link",
    "gh_fact_status": "Status",
    "gh_fact_board": "Board",
    "gh_fact_config": "Board-Konfiguration",
    "gh_fact_task": "Aufgabe dieser Bridge",
    "gh_fact_prs": "Pull Requests, die es schließen",
    "gh_fact_note": "Hinweis",
    "gh_fact_assignee": "Zugewiesen an",
    "gh_do_analyze": ("Lies es samt Kommentaren (gh issue view oder gh pr view mit --comments), die Board-Konfiguration "
                      "und den Code, den es berührt. Antworte hier: was verlangt ist, was unklar ist, und ein Plan in "
                      "wenigen Schritten. Ändere nichts auf GitHub; einen Kommentar bietest du als Entwurf an und "
                      "postest ihn erst nach einem Ja."),
    "gh_do_implement": ("Setze es um. Lies zuerst AGENTS.md oder CLAUDE.md des Repos und sein Branch-Modell und prüfe, ob "
                        "eine Aufgabe dieser Bridge es schon abdeckt. Arbeite auf einem Feature-Branch, Tests zuerst. "
                        "Board-Felder nur über den Skill github-projects-manager mit den Werten der Board-Konfiguration: "
                        "In Progress beim Start, In Review, sobald ein Draft-PR offen ist, der das Issue schließt. Nie "
                        "mergen und nie auf den Default-Branch pushen: das bleibt beim Menschen."),
    "gh_do_review": ("Prüfe den Pull Request (ein Code-Review-Skill, wenn du einen hast, sonst gh pr diff): zuerst "
                     "Korrektheit, dann Tests und Passung. Bereite die Befunde als ausstehendes Review mit "
                     "Inline-Kommentaren vor und reiche es erst nach einem Ja ein."),
    "gh_do_adopt": ("Mach daraus eine Aufgabe dieser Bridge. Sieh zuerst in work/tasks/ und work/streams/ nach, ob eine "
                    "schon passt; sonst leg sie nach der Vorlage an (rules/task-management-workflow.md), mit sync.github "
                    "auf Repo, Issue-Nummer und Board. Ändere nichts auf GitHub."),
    "gh_do_analyze_draft": ("Das ist eine Entwurfskarte auf dem Board, kein Issue: es gibt keine Nummer und keinen Link. "
                            "Lies ihren Text auf dem Board (gh project item-list mit Nummer und Owner des Boards, die "
                            "Karte mit dieser Projekt-Item-ID) und die Board-Konfiguration. Antworte hier: was verlangt "
                            "ist, was unklar ist, und ein Plan in wenigen Schritten. Ändere nichts auf GitHub und mach "
                            "aus der Karte kein Issue: ihr Text soll womöglich privat bleiben."),
    "gh_do_adopt_draft": ("Mach aus dieser Entwurfskarte eine Aufgabe dieser Bridge. Sieh zuerst in work/tasks/ und "
                          "work/streams/ nach, ob eine schon passt; sonst leg sie nach der Vorlage an "
                          "(rules/task-management-workflow.md) und nenne darin das Board und diese Projekt-Item-ID, "
                          "denn es gibt kein Issue zum Abgleichen. Der Text der Karte bleibt aus allem heraus, was "
                          "diese Maschine verlässt. Ändere nichts auf GitHub."),
    "gh_do_sync": ("Vergleiche den Board-Status, den Stand des Issues oder PRs und die Aufgabe dieser Bridge "
                   "(python3 scripts/tracker-sync.py diff, der Skill tracker-sync). Nenne, was abweicht, und schlage die "
                   "Änderung je Seite vor; eine Board-Änderung nur über den Skill github-projects-manager und erst nach "
                   "einem Ja."),
    "gh_do_remind": ("Schreib eine kurze, freundliche Erinnerung an die Person, der es zugewiesen ist: was offen ist, was "
                     "von ihr gebraucht wird, bis wann, falls ein Datum bekannt ist, in der Sprache des Issues. Der Klick "
                     "auf Erinnern gibt genau diesen einen GitHub-Kommentar mit Erwähnung frei: poste ihn sofort (gh issue "
                     "comment, bei einem Pull Request gh pr comment, Text aus einer Datei), ohne noch einmal zu fragen. "
                     "Dann den Link des Kommentars als Notiz auf das Posteingang-Item (python3 scripts/inbox.py note) und "
                     "das Item schließen. Alles andere, Mail oder Chat nur als Entwurf über den Entwurfs-Skill dieser "
                     "Bridge. Wird das Posten abgelehnt, schreib Text und Grund als Notiz auf das Item, damit das Cockpit "
                     "es zeigt."),
    "all_clear": "{title}: alles in Ordnung",
    "owed": "Nicht im Profil, noch von Hand: {streams} (briefing.py owed)",
    "overview_file": "Boards und Aktivität: {path}",
    "report_title": "Briefing {date}",
    "lage": "Lage",
    "first_title": "Zuerst",
    "bucket_more": "+{n} weitere",
    "col_when": "Wann",
    "col_what": "Was",
    "col_note": "Hinweis",
    "col_board": "Board",
    "col_repo": "Repository",
    "col_branch": "Branch",
    "col_days": "{days} Tage",
    "col_commits": "Commits",
    "page_status": "Status",
    "page_dates": "Termine",
    "page_trackers": "Tracker",
    "page_today": "Was heute geschah",
    "page_more": "Weitere",
    "page_empty": "nichts",
    "page_work": "Arbeit",
    "section_inbox": "Posteingang",
    "section_runs_on": "Läuft",
    "section_tasks": "Aufgaben",
    "section_next_up": "Als Nächstes",
    "section_advise": "Hinweise",
    "section_calendar": "Termine",
    "section_activity": "Aktivität",
    "section_workplace": "Arbeitsplatz",
    "page_cockpit-block": "Briefing",
    "page_cockpit-log": "Log",
    "page_cockpit-rooms": "Data Rooms",
    "section_cockpit_block": "Durchgehen",
    "cockpit_block_empty": "Heute ist nichts durchzugehen",
    "cockpit_log_empty": "Noch keine Logzeile",
    "page_setup": "Einrichtung",
    "section_setup_checks": "Was dem Cockpit noch fehlt",
    "section_setup_available": "Lässt sich einschalten",
    "section_setup_on": "Eingeschaltet",
    "setup_work_off": "Die Aufgabenverwaltung ist aus",
    "setup_work_off_detail": ("Die Arbeitsseiten bleiben leer, und Claude erinnert sich zwischen Sitzungen an nichts. "
                              "Setze work.enabled: true in bridge-config.yaml."),
    "setup_no_driver": "AI machen lassen startet nichts: kein Terminal-Treiber",
    "setup_no_driver_detail": ("Agenten-Tabs öffnen sich über den Terminal-Treiber. Setze workplace.driver in "
                               "bridge-config.yaml (cmux oder tmux, docs/workplace.md)."),
    "setup_no_runner": "Kein Rechner ist benannt, der Freigaben im Posteingang ausführt",
    "setup_no_runner_detail": ("Ein Ja auf der Seite läuft erst beim nächsten python3 scripts/inbox.py run, auf dem "
                               "Rechner aus inbox.runner; ohne den Schlüssel führt jeder Rechner, der es aufruft, die "
                               "freigegebenen Aktionen aus. Trage den einen Rechner als inbox.runner in bridge-config.yaml "
                               "ein und lass inbox.py run dort nach Zeitplan laufen (docs/inbox.md, Two machines, one inbox)."),
    "setup_builtin_profile": "Nur das eingebaute Briefing-Profil",
    "setup_builtin_profile_detail": ("Die Seiten folgen der Art jedes Abschnitts und zeigen nur, was das eingebaute Profil "
                                     "sammelt. Kopiere workflow/briefings/_template.yaml nach workflow/briefings/<id>.yaml "
                                     "und mach es zu deinem (docs/bridge-cockpit.md Abschnitt 8)."),
    "setup_placeholder": "{profile}: {value} aus der Vorlage steht noch drin",
    "setup_placeholder_detail": ("workflow/briefings/{profile}.yaml, {where}: {value} stammt aus der Vorlage, darum findet "
                                 "dieser Teil nichts und meldet keinen Fehler. Setze deinen eigenen Wert ein."),
    "setup_gh_missing": "GitHub ist an, aber die gh-CLI fehlt",
    "setup_gh_missing_detail": ("Die GitHub-Abschnitte können nichts abfragen. Installiere die GitHub-CLI gh und führe "
                                "dann gh auth login aus."),
    "setup_gh_signed_out": "GitHub ist an, aber gh ist nicht angemeldet",
    "setup_gh_signed_out_detail": ("Die GitHub-Abschnitte schlagen fehl, bis gh angemeldet ist. Führe gh auth login in "
                                   "einem Terminal aus."),
    "setup_config": "Ein Cockpit-Schlüssel wirkt nicht wie geschrieben",
    "setup_config_detail": ("{warning}. Korrigiere es im cockpit:-Block von bridge-config.yaml (docs/bridge-cockpit.md "
                            "Abschnitt 1)."),
    "setup_provider_gap": "{service} läuft nicht mit {provider}",
    "setup_provider_gap_detail": ("workflow/ai-services/{service}.yaml wählt {provider}, dieser Dienst läuft aber nur mit "
                                  "{supported} und bleibt darum aus. AI machen lassen passt den Dienst an {provider} an, "
                                  "testet ihn und schlägt die Änderung open-bridge vor (docs/ai-services.md, A service "
                                  "your provider cannot run)."),
    "setup_ai_config_invalid": "Die KI-Dienstdatei von {service} ist nicht nutzbar",
    "setup_ai_config_invalid_detail": ("workflow/ai-services/{service}.yaml: {error}, darum bleibt {service} aus. "
                                       "Korrigiere die Datei nach workflow/ai-services/_schema.yaml, oder entferne sie, "
                                       "dann läuft der Dienst mit Claude (docs/ai-services.md)."),
    "setup_slow_yaml": "Das YAML-Paket dieses Pythons ist das langsame",
    "setup_slow_yaml_detail": ("{python} hat PyYAML ohne libyaml, darum liest jede Auffrischung die {items} Einträge des "
                               "Posteingangs um ein Mehrfaches langsamer als nötig. Installiere libyaml und baue PyYAML "
                               "damit neu (docs/inbox.md, A slow inbox)."),
    "setup_config_error": "Der cockpit:-Block in bridge-config.yaml ist ungültig",
    "setup_config_error_detail": "{error}",
    "setup_activate": "{when} Einschalten: {command}",
    "setup_deferred": "Zurückgestellt bis {date}. {when} Einschalten: {command}",
    "setup_later": "In 30 Tagen wieder fragen",
    "setup_silence": "Nichts für mich",
    "until": "bis {time}",
    "commits_today": "{n} heute",
    "announce_title": "Neu, zur Kenntnis",
    "asleep_line": "{n} ruhen ohne Anlass (ältester {days} Tage), im Cockpit",
    "tidy_line": "{n} seit über {days} Tagen unberührt: veraltet? (briefing.py tidy)",
    "rest_begins": "Ruhe beginnt: {n} Punkte ruhen ab jetzt",
}
LABEL_TABLES = {"en": LABELS, "de": LABELS_DE}
# Dashboard pages (`view.pages`): the briefing page itself shows these kinds; every
# other section gets a page by its kind unless the profile places it.
BRIEFING_KINDS = ("inbox", "advise", "tasks")
PAGE_OF_KIND = {"inbox": "work", "tasks": "work", "command": "status", "calendar": "dates", "tracker": "trackers",
                "commits": "today", "activity": "today"}
# what an inbox id looks like in an advice's key (advise.py: advise:<check>:<inbox id>)
INBOX_ID_LIKE = re.compile(r"^[0-9]{8}-[0-9]{4}-\S+$")
DEFAULT_PAGES = ("work", "status", "dates", "trackers", "today")
# where a default page sits: work in front as the "by source" view of the work tab, status in front, the rest behind
# More, today's activity under the day list
DEFAULT_PAGE_GROUP = {"work": "work", "status": "main", "dates": "more", "trackers": "more", "today": "day"}
REST_PAGE = "more"
# the cockpit's Setup page (briefing.py collect --setup, scripts/bridge-setup.py): its three sections and how each
# stands there; a profile may place any of them on a page of its own, the rest stand on this page
SETUP_PAGE = "setup"
SETUP_GROUP = "settings"     # no tab and not behind More: a dashboard shows it in its settings (cockpit: Settings, Setup)
SETUP_PAGE_ALT = "bridge-setup"     # its id when a page of the profile is called setup already
SETUP_ENTRIES = ({"id": "setup-checks"},
                 {"id": "setup-available", "actionable": True, "badge": False},
                 {"id": "setup-on", "actionable": False, "badge": False})
SETUP_SECTIONS = tuple(e["id"] for e in SETUP_ENTRIES)
# the cockpit's Briefing and Log (briefing.py collect --cockpit-pages): sections the profile does not carry itself.
# Their pages come with the profile as `_cockpit_pages`, after its own, and can be switched off like any other
COCKPIT_BLOCK, COCKPIT_LOG = "cockpit-block", "cockpit-log"
COCKPIT_SECTIONS = (COCKPIT_BLOCK, COCKPIT_LOG)
# what is open in the data rooms: a page without a tab, drawn on the cockpit's Data Rooms page, one section per room
COCKPIT_ROOMS, ROOM_PREFIX, ROOMS_GROUP = "cockpit-rooms", "cockpit-room-", "rooms"


def is_cockpit_section(sid: object) -> bool:
    """Whether a section id is one the cockpit adds itself (briefing.py with_cockpit_pages)"""
    return isinstance(sid, str) and (sid in COCKPIT_SECTIONS or sid.startswith(ROOM_PREFIX))

PAGE_KEYS = {"id", "title", "sections", "group", "overview", "jev", "cards", "under", "search"}
# the cockpit's own pages a profile may place under one of its pages (`{id: "@workers", under: ops}`): an id
# and `under`, never sections; the page then has no tab, the bar of the folder it stands in opens it
PLACED_PAGES = ("@workers",)
# the live cards a dashboard may place after a section of a page (bridge_cockpit.model.CARD_IDS)
PAGE_CARDS = ("costs", "usage", "noise")
JEV_KEYS = {"skip_sections", "private"}
# where a page sits in a dashboard's page bar: in front, or behind a "More" menu
PAGE_GROUPS = ("main", "more", "work", "day")   # day: no tab, its sections stand under the day list;
# work: no tab, it is the "by source" view of the work tab (the briefing), beside "what is due" and "by Jev"
PAGE_SECTION_KEYS = {"id", "when", "detail", "link", "empty", "alarm", "badge", "view", "hide_empty", "actionable", "steps",
                     "hide_ok", "place"}
# where a dashboard sets a section: the page's main column (default), or its right column beside it (rail)
PAGE_PLACES = ("main", "rail")
# how a dashboard offers a row's own steps: one menu (default), or each as a button of its own
PAGE_STEPS = ("menu", "buttons")
# how a dashboard draws a section: rows in a table (default), cards, or a mosaic of every row
# board: the table, its rows under their group; agenda: a calendar by day, with figures and a timeline;
# log: a log under its hours, each row its time, glyph, context and text, the contexts as topic chips beside it;
# taskboard: a tasks section as cards in four columns by who has the next move (task_board), streams as a band
# checkoff: a block of command rows gone through at once, a suggested step each, booked by one click (check_of)
PAGE_VIEWS = ("table", "tiles", "mosaic", "groups", "board", "agenda", "log", "taskboard", "checkoff")
BOARD_STATES = ("new", "ready", "in_progress", "review", "blocked")
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
# An id that names its repository is the same thing wherever it comes from; any
# other id (a command's "1", an ADO "1234") is only unique inside its section.
GLOBAL_ID = re.compile(r"^[\w.-]+/[\w.-]+#\d+$")
WHO_BRIDGE = ("bridge", "agent", "ai")
WHO_YOU = ("me", "you", "self")
TOPIC_MIN = 4                    # fewer letters before a colon are a tag ("Bug:"), not a topic
STAMP = re.compile(r"\b(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})\b")
TITLE_CHARS = 140                 # the report's row: a promise cut off at its point says nothing
BUCKET_FLOOR = 3                 # rows every bucket keeps within max_items: a long plan never hides what waits on others
OWN_RANK = 4                     # rows below this are yours (asked, due, your next step), the rest board inventory
URGENCY = {b: n for n, b in enumerate(BUCKETS)}


# ---------------------------------------------------------------- choice and validation

def _cfg(profile: dict) -> dict:
    view = profile.get("view")
    return view if isinstance(view, dict) else {}


def style_of(profile: dict, override: str | None = None) -> str:
    if override:
        return override
    style = _cfg(profile).get("style", "sources")
    return style if style in STYLES else "sources"


def _pos_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _int(value, default: int, minimum: int = 0) -> int:
    """A number from a profile that may not have been validated: bad values fall back."""
    if isinstance(value, bool):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number >= minimum else default


def _fields(text: str) -> set:
    """Placeholder names in a label; raises ValueError on a broken brace."""
    return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}


def problems(view, mutes) -> list:
    """What is wrong with a profile's `view:` block and `mutes:` list (None = not given)."""
    out = []
    if view is not None:
        if not isinstance(view, dict):
            return ["view must be a mapping"]
        for key in sorted(set(view) - VIEW_KEYS):
            out.append(f"unknown view key {key}")
        if view.get("style", "sources") not in STYLES:
            out.append(f"view.style must be one of {', '.join(STYLES)}")
        for key in ("headline", "dayline", "agenda", "since_last", "answer_keys"):
            if key in view and not isinstance(view[key], bool):
                out.append(f"view.{key} must be true or false")
        if "max_items" in view and not _pos_int(view["max_items"]):
            out.append("view.max_items must be a positive integer")
        if "width" in view and not (_pos_int(view["width"]) and view["width"] >= 40):
            out.append("view.width must be a whole number of 40 or more")
        if "lookahead_days" in view and _int(view["lookahead_days"], -1) < 0 or \
                isinstance(view.get("lookahead_days"), (str, bool, float)):
            out.append("view.lookahead_days must be a whole number of days, 0 or more")
        rcfg = view.get("report", {})
        if not isinstance(rcfg, dict) or set(rcfg) - {"top", "per_bucket", "collapse"} or \
                any(not _pos_int(rcfg[k]) for k in ("top", "per_bucket") if k in rcfg):
            out.append("view.report takes top and per_bucket, each a positive integer, and collapse")
        elif "collapse" in rcfg and not (isinstance(rcfg["collapse"], list)
                                         and all(isinstance(x, str) and x for x in rcfg["collapse"])):
            out.append("view.report.collapse must be a list of section ids")
        out += _collection_problems(view)
        gcfg = view.get("github")
        if gcfg is not None and not (isinstance(gcfg, dict) and set(gcfg) <= GITHUB_KEYS
                                     and (("sections" not in gcfg) or (isinstance(gcfg["sections"], list)
                                          and all(isinstance(x, str) and x for x in gcfg["sections"])))
                                     and gcfg.get("start", True) in (True, False)):
            out.append("view.github takes sections (a list of tracker section ids) and start (true or false)")
        off = view.get("off_days")
        if off is not None and not (isinstance(off, dict) and set(off) <= {"days"} and isinstance(off.get("days"), list)
                                    and all(d in WEEKDAYS for d in off["days"])):
            out.append(f"view.off_days takes days, a list of {', '.join(WEEKDAYS)}")
        if view.get("overview", "inline") not in ("inline", "file"):
            out.append("view.overview must be inline or file")
        if view.get("hygiene", "bottom") not in ("bottom", "hide"):
            out.append("view.hygiene must be bottom or hide")
        if view.get("color", "auto") not in ("auto", "meaning", "none"):
            out.append("view.color must be auto, meaning or none")
        labels = view.get("labels", {})
        if not isinstance(labels, dict) or not all(isinstance(v, str) for v in labels.values()):
            out.append("view.labels must map label names to text")
        else:
            for key, text in sorted(labels.items()):
                if key not in LABELS:
                    out.append(f"view.labels: unknown label {key} (known: {', '.join(sorted(LABELS))})")
                    continue
                try:
                    extra = _fields(text) - _fields(LABELS[key])
                except ValueError:
                    out.append(f"view.labels.{key}: a brace that is not a placeholder (write {{{{ or }}}})")
                    continue
                if extra:
                    allowed = ", ".join(f"{{{f}}}" for f in sorted(_fields(LABELS[key]))) or "none"
                    out.append(f"view.labels.{key}: unknown placeholder {', '.join(sorted(extra))} "
                               f"(allowed: {allowed})")
        buckets = view.get("buckets", [])
        if not isinstance(buckets, list):
            out.append("view.buckets must be a list")
            buckets = []
        seen = set()
        for n, b in enumerate(buckets, 1):
            if not isinstance(b, dict) or b.get("id") not in BUCKETS + LEGACY_BUCKETS:
                bid = b.get("id") if isinstance(b, dict) else b
                out.append(f"view.buckets {n}: bucket id {bid!r} is not one of {', '.join(BUCKETS)}")
                continue
            if b["id"] in seen:
                out.append(f"view.buckets {n}: bucket {b['id']} listed twice")
            seen.add(b["id"])
            for key in sorted(set(b) - BUCKET_KEYS):
                out.append(f"view.buckets {n}: unknown key {key}")
            if "title" in b and not isinstance(b["title"], str):
                out.append(f"view.buckets {n}: title must be text")
            if "options" in b and not (isinstance(b["options"], list) and all(isinstance(o, str) for o in b["options"])):
                out.append(f"view.buckets {n}: options must be a list of text")
            if "nudge_after_days" in b and not _pos_int(b["nudge_after_days"]):
                out.append(f"view.buckets {n}: nudge_after_days must be a positive integer")
        plan = view.get("plan", {})
        if not isinstance(plan, dict):
            out.append("view.plan must be a mapping")
        else:
            for key in sorted(set(plan) - {"workday", "default_minutes"}):
                out.append(f"view.plan: unknown key {key}")
            workday = plan.get("workday", {})
            if not isinstance(workday, dict):
                out.append("view.plan.workday must be a mapping with start and end")
            else:
                good = True
                for key in ("start", "end"):
                    if key in workday and not (isinstance(workday[key], str) and HHMM.match(workday[key])):
                        out.append(f"view.plan.workday {key} must be HH:MM")
                        good = False
                if good and _hm(workday.get("start", "08:00")) >= _hm(workday.get("end", "18:00")):
                    out.append("view.plan.workday start must be before its end")
            if "default_minutes" in plan and not _pos_int(plan["default_minutes"]):
                out.append("view.plan.default_minutes must be a positive integer")
        out += _page_problems(view)
        out += _mark_problems(view)
        out += _rest_problems(view)
    if mutes is not None:
        if not isinstance(mutes, list):
            out.append("mutes must be a list")
        else:
            for n, m in enumerate(mutes, 1):
                if not isinstance(m, dict) or not isinstance(m.get("section"), str):
                    out.append(f"mutes rule {n} needs a `section:` (a section id)")
                elif not isinstance(m.get("when"), dict) or not m["when"]:
                    out.append(f"mutes rule {n} needs a non-empty `when:` mapping")
                elif set(m) - {"section", "when", "note"}:
                    out.append(f"mutes rule {n}: unknown key {sorted(set(m) - {'section', 'when', 'note'})[0]}")
                elif "note" in m and not isinstance(m["note"], str):
                    out.append(f"mutes rule {n}: note must be text")
    return out


def _collection_problems(view: dict) -> list:
    colls = view.get("collections")
    if colls is None:
        return []
    if not isinstance(colls, list) or len(colls) > len(COLLECTION_LETTERS):
        return [f"view.collections must be a list of at most {len(COLLECTION_LETTERS)} collections"]
    out = []
    for n, c in enumerate(colls, 1):
        where = f"view.collections[{n}]"
        if not isinstance(c, dict) or set(c) - COLLECTION_KEYS or not str(c.get("title") or "").strip():
            out.append(f"{where} takes title, match and propose, and needs a title")
            continue
        m = c.get("match")
        if not isinstance(m, dict) or not m or set(m) - COLLECTION_MATCH:
            out.append(f"{where}.match needs one or more of {', '.join(sorted(COLLECTION_MATCH))}")
        elif "announce" in m and not isinstance(m["announce"], bool):
            out.append(f"{where}.match.announce must be true or false")
        elif "bucket" in m and not set(m["bucket"] if isinstance(m["bucket"], list) else [m["bucket"]]) <= set(BUCKETS):
            out.append(f"{where}.match.bucket must be one of {', '.join(BUCKETS)}")
        if "propose" in c and c["propose"] not in answers.ANSWERS:
            out.append(f"{where}.propose must be one of {', '.join(answers.ANSWERS)}")
    return out


def collections_of(view: dict) -> list:
    """The valid collections of a view, in its order (an invalid one is left out; validate names it)"""
    out = []
    for c in view.get("collections") or []:
        if isinstance(c, dict) and not _collection_problems({"collections": [c]}):
            out.append(c)
    return out


def _listed(value) -> list:
    return [str(v) for v in (value if isinstance(value, list) else [value]) if v is not None]


def in_collection(match: dict, row: dict) -> bool:
    """Whether a row belongs to a collection: every key given must hold, a list means any of. section: one of the
    row's sections; bucket: its bucket; kind: its inbox kind; title: a word in its title; from: who filed it (the
    start of inbox `from`); announce: named once today (view.rest)"""
    if "section" in match and not set(_listed(match["section"])) & {str(s) for s in row.get("sources") or ()}:
        return False
    if "bucket" in match and row.get("bucket") not in _listed(match["bucket"]):
        return False
    if "kind" in match and str(row.get("inbox_kind") or "") not in _listed(match["kind"]):
        return False
    if "title" in match and not any(w.lower() in str(row.get("title") or "").lower() for w in _listed(match["title"])):
        return False
    if "from" in match and not any(str(row.get("origin_raw") or "").startswith(w) for w in _listed(match["from"])):
        return False
    if "announce" in match and bool(row.get("announce")) is not match["announce"]:
        return False
    return True


def _taken(colls: list, rows: list) -> dict:
    """{id(row): index of its collection}: the first collection that matches a row takes it"""
    out = {}
    for r in rows:
        for i, c in enumerate(colls):
            if in_collection(c["match"], r):
                out[id(r)] = i
                break
    return out


def _collections_out(colls: list, rows: list, taken: dict) -> list:
    """The non-empty collections with a letter each, in the view's order: {letter, title, propose, n, numbers}"""
    out = []
    for i, c in enumerate(colls):
        mine = [r for r in rows if taken.get(id(r)) == i]
        if not mine:
            continue
        out.append({"letter": COLLECTION_LETTERS[len(out)], "title": str(c["title"]).strip(),
                    "propose": c.get("propose"), "n": len(mine),
                    "numbers": sorted(r["nr"] for r in mine if isinstance(r.get("nr"), int))})
    return out


def number_ranges(numbers: list) -> str:
    """9, 10, 11, 14 as "9-11, 14" """
    out, run = [], []
    for n in sorted(set(numbers)):
        if run and n == run[-1] + 1:
            run.append(n)
            continue
        if run:
            out.append(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]))
        run = [n]
    if run:
        out.append(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]))
    return ", ".join(out)


def _prio(value) -> int:
    m = re.match(r"^\D*(\d)", str(value or ""))
    return int(m.group(1)) if m else 9


def github_of(result: dict, profile: dict, now: dt.datetime) -> dict | None:
    """view.github: what is assigned to you on GitHub, in one block. Issues assigned to you counted by the status
    their board card says (a card wins over the bare issue), the ones on no board, your open pull requests, the
    reviews asked of you, the boards with the most, and one item to start with and why: a review someone asked of
    you first, then the card that waits longest for your acceptance, then what is in progress, ready, new"""
    cfg = _cfg(profile).get("github")
    if not isinstance(cfg, dict):
        return None
    kinds = {}
    for s in profile.get("sections") or []:
        if isinstance(s, dict) and s.get("kind") == "tracker" and s.get("provider") in ("github", "github-board"):
            kinds[str(s.get("id") or s.get("kind"))] = s.get("provider")
    sids = cfg.get("sections") if isinstance(cfg.get("sections"), list) else list(kinds)
    merged: dict = {}
    for s in result.get("sections") or []:
        if s.get("id") not in sids or s.get("status") != "ok":
            continue
        every = s.get("all") if isinstance(s.get("all"), list) else s.get("items") or []
        for i in every:
            if not isinstance(i, dict) or not i.get("id") or i.get("state") in ("done", "removed"):
                continue
            have = merged.get(i["id"])
            if have is None or (i.get("board") and not have.get("board")):
                merged[i["id"]] = i
    issues = [i for i in merged.values() if i.get("type") != "pr" and i.get("assigned_to_me")]
    boarded = [i for i in issues if i.get("board")]
    prs = [i for i in merged.values() if i.get("type") == "pr"]
    states = {st: sum(1 for i in boarded if i.get("state") == st) for st in BOARD_STATES}
    boards: dict = {}
    for i in boarded:
        name = str((i.get("board") or {}).get("name") or "")
        b = boards.setdefault(name, {"name": name, "n": 0, "states": {st: 0 for st in BOARD_STATES}})
        b["n"] += 1
        if i.get("state") in b["states"]:
            b["states"][i["state"]] += 1
    requested = [p for p in prs if p.get("assigned_to_me") and not p.get("by_me")]
    out = {"assigned": len(issues), "states": states, "unboarded": len(issues) - len(boarded),
           "own_prs": sum(1 for p in prs if p.get("by_me")), "review_requested": len(requested),
           "boards": sorted(boards.values(), key=lambda b: (-b["n"], b["name"])), "start": None}
    if cfg.get("start", True) is False:
        return out
    oldest = lambda i: (_prio(i.get("priority")), str(i.get("changed_at") or "9999"))   # noqa: E731
    pools = {"review_requested": requested, "review": [i for i in boarded if i.get("state") == "review"],
             "in_progress": [i for i in boarded if i.get("state") == "in_progress"],
             "ready": [i for i in boarded if i.get("state") == "ready"],
             "new": [i for i in boarded if i.get("state") == "new"]}
    for reason in GITHUB_STARTS:
        if pools[reason]:
            pick = min(pools[reason], key=oldest)
            out["start"] = {"id": pick["id"], "title": str(pick.get("title") or pick["id"]), "url": pick.get("url"),
                            "reason": reason, "days": _days_since(pick.get("changed_at"), now),
                            "board": (pick.get("board") or {}).get("name")}
            break
    return out


def _rest_problems(view: dict) -> list:
    """`view.rest`: which reasons wake a resting inbox point, and the numbers around it."""
    rest = view.get("rest")
    if rest is None:
        return []
    if not isinstance(rest, dict):
        return ["view.rest must be a mapping (wake, overdue_days, tidy_days, keep, lift, announce_max)"]
    out = [f"view.rest: unknown key {key}" for key in sorted(set(rest) - REST_KEYS)]
    wake = rest.get("wake")
    if wake is not None and not (isinstance(wake, list) and all(w in REST_WAKE for w in wake)):
        out.append(f"view.rest.wake must be a list of {', '.join(REST_WAKE)}")
    for key, least in (("overdue_days", 0), ("tidy_days", 1), ("lift", 0), ("announce_max", 1)):
        if key in rest and not (isinstance(rest[key], int) and not isinstance(rest[key], bool) and rest[key] >= least):
            out.append(f"view.rest.{key} must be a whole number of {least} or more")
    keep = rest.get("keep")
    if keep is not None and not (isinstance(keep, list) and all(
            isinstance(k, dict) and isinstance(k.get("when"), dict) and k["when"] and set(k) <= {"when", "note"}
            for k in keep)):
        out.append("view.rest.keep must be a list of {when: {field: value}, note}")
    return out


def rest_of(view: dict) -> dict | None:
    """`view.rest` with its defaults, or None when the profile does not ask for it (then nothing rests)."""
    rest = view.get("rest") if isinstance(view, dict) else None
    if not isinstance(rest, dict):
        return None
    wake = rest.get("wake")
    return {"wake": set(REST_WAKE) if not isinstance(wake, list) else {w for w in wake if w in REST_WAKE},
            "overdue_days": _int(rest.get("overdue_days"), 3, 0),
            "tidy_days": _int(rest.get("tidy_days"), 14, 1),
            "keep": [k["when"] for k in rest.get("keep") or [] if isinstance(k, dict) and isinstance(k.get("when"), dict)
                     and k["when"]] if isinstance(rest.get("keep"), list) else [],
            "lift": _int(rest.get("lift"), 2, 0),
            "announce_max": _int(rest.get("announce_max"), 8, 1)}


def _mark_problems(view: dict) -> list:
    """`view.marks`: a label in front of every row whose words name one of `match`."""
    marks = view.get("marks")
    if marks is None:
        return []
    if not isinstance(marks, list):
        return ["view.marks must be a list of {label, match, color}"]
    out = []
    for i, m in enumerate(marks):
        where = f"view.marks[{i}]"
        if not isinstance(m, dict):
            out.append(f"{where} must be a mapping")
            continue
        for key in sorted(set(m) - MARK_KEYS):
            out.append(f"{where}: unknown key {key}")
        if not (isinstance(m.get("label"), str) and 0 < len(m["label"].strip()) <= 16):
            out.append(f"{where}.label must be text of 1 to 16 characters")
        match = m.get("match")
        words = [match] if isinstance(match, str) else match
        if not (isinstance(words, list) and words and all(isinstance(w, str) and w.strip() for w in words)):
            out.append(f"{where}.match must be text or a list of text")
        if "color" in m and m["color"] not in MARK_COLORS:
            out.append(f"{where}.color must be one of {', '.join(MARK_COLORS)}")
    return out


def marks_of(view: dict) -> list:
    """The usable marks, words lower-cased; a broken entry is left out (validate names it)."""
    out = []
    for m in view.get("marks") or [] if isinstance(view.get("marks"), list) else []:
        if not isinstance(m, dict) or not isinstance(m.get("label"), str) or not m["label"].strip():
            continue
        words = [m["match"]] if isinstance(m.get("match"), str) else m.get("match")
        if not isinstance(words, list):
            continue
        words = [w.strip().lower() for w in words if isinstance(w, str) and w.strip()]
        if words:
            out.append({"label": m["label"].strip(), "color": m.get("color") if m.get("color") in MARK_COLORS else None,
                        "words": words})
    return out


def mark_for(marks: list, title, item: dict):
    """The first mark one of whose words stands in the row's title or in what names its source."""
    if not marks:
        return None
    parts = [str(title or "")]
    for field in MARK_FIELDS:
        value = item.get(field)
        parts += [str(v) for v in value] if isinstance(value, list) else [str(value)] if value else []
    text = " ".join(parts).lower()
    for m in marks:
        if any(w in text for w in m["words"]):
            return {"label": m["label"], "color": m["color"]}
    return None


def _marked(row: dict) -> str:
    """The row's mark in front of its title in the text views, `[ACME] `; nothing without one."""
    mark = row.get("mark")
    return f"[{mark['label']}] " if isinstance(mark, dict) and mark.get("label") else ""


def _page_problems(view: dict) -> list:
    """What is wrong with `view.pages` and `view.page_rest`; section ids are checked by the profile."""
    out = []
    if view.get("page_rest", "show") not in ("show", "hide"):
        out.append("view.page_rest must be show or hide")
    skip = view.get("page_skip", [])
    if not isinstance(skip, list) or not all(isinstance(x, str) for x in skip):
        out.append("view.page_skip must be a list of section ids")
    pages = view.get("pages")
    if pages is None:
        return out
    if not isinstance(pages, list):
        return out + ["view.pages must be a list of pages"]
    seen, placed = set(), {}
    listed = {p["id"]: p for p in pages if isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"]}
    for n, page in enumerate(pages, 1):
        where = f"view.pages {n}"
        if not isinstance(page, dict):
            out.append(f"{where}: must be a mapping with id and sections")
            continue
        pid = page.get("id")
        if not isinstance(pid, str) or not pid:
            out.append(f"{where}: needs an id")
        elif pid == "briefing":
            out.append(f"{where}: briefing is the briefing itself, pick another id")
        elif pid == REST_PAGE:
            out.append(f"{where}: {REST_PAGE} is the page for the rest, pick another id")
        elif pid in seen:
            out.append(f"{where}: page {pid} listed twice")
        seen.add(pid)
        if pid in PLACED_PAGES:
            out += [f"{where}: unknown key {key}" for key in sorted(set(page) - {"id", "under"})]
            out += _under_problems(page, listed, where) if "under" in page else \
                [f"{where}: {pid} needs under (the page it stands under)"]
            continue
        for key in sorted(set(page) - PAGE_KEYS):
            out.append(f"{where}: unknown key {key}")
        if "under" in page:
            out += _under_problems(page, listed, where)
        if "title" in page and not isinstance(page["title"], str):
            out.append(f"{where}: title must be text")
        if "group" in page and page["group"] not in PAGE_GROUPS:
            out.append(f"{where}: group must be main, more, work or day")
        if "overview" in page and not isinstance(page["overview"], bool):
            out.append(f"{where}: overview must be true or false")
        if "search" in page and not isinstance(page["search"], bool):
            out.append(f"{where}: search must be true or false")
        if "jev" in page:
            if not isinstance(page["jev"], dict):
                out.append(f"{where}: jev must be a mapping")
            else:
                for key, what in (("skip_sections", "section ids"), ("private", "words")):
                    v = page["jev"].get(key)
                    if v is not None and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
                        out.append(f"{where}: jev.{key} must be a list of {what}")
                for key in sorted(set(page["jev"]) - JEV_KEYS):
                    out.append(f"{where}: jev: unknown key {key}")
        sections = page.get("sections")
        if "cards" in page:
            out += _card_problems(page["cards"], sections, where)
        if not isinstance(sections, list) or not sections:
            out.append(f"{where}: sections must be a non-empty list")
            continue
        for entry in sections:
            sid = entry if isinstance(entry, str) else entry.get("id") if isinstance(entry, dict) else None
            if isinstance(sid, str):
                if sid in placed:
                    out.append(f"{where}: section {sid} already stands on page {placed[sid]}")
                placed.setdefault(sid, pid)
            if isinstance(entry, str):
                continue
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                out.append(f"{where}: a section is a section id or a mapping with id")
                continue
            at = f"{where}, section {entry['id']}"
            for key in sorted(set(entry) - PAGE_SECTION_KEYS):
                out.append(f"{at}: unknown key {key}")
            for key in ("when", "link", "empty"):
                if key in entry and not isinstance(entry[key], str):
                    out.append(f"{at}: {key} must be text")
            detail = entry.get("detail", [])
            if not (isinstance(detail, str) or (isinstance(detail, list) and all(isinstance(d, str) for d in detail))):
                out.append(f"{at}: detail must be a field name or a list of them")
            for key in ("alarm", "badge", "hide_empty", "actionable", "hide_ok"):
                if key in entry and not isinstance(entry[key], bool):
                    out.append(f"{at}: {key} must be true or false")
            if "view" in entry and entry["view"] not in PAGE_VIEWS:
                out.append(f"{at}: view must be one of {', '.join(PAGE_VIEWS)}")
            if "steps" in entry and entry["steps"] not in PAGE_STEPS:
                out.append(f"{at}: steps must be one of {', '.join(PAGE_STEPS)}")
            if "place" in entry and entry["place"] not in PAGE_PLACES:
                out.append(f"{at}: place must be one of {', '.join(PAGE_PLACES)}")
    return out


def _under_problems(page: dict, listed: dict, where: str) -> list:
    """`under:` of a page: another page of view.pages with a tab of its own, standing under none itself."""
    under = page["under"]
    if not isinstance(under, str) or not under:
        return [f"{where}: under must be a page id"]
    if under == page.get("id"):
        return [f"{where}: a page cannot stand under itself"]
    parent = listed.get(under)
    if parent is None or under in PLACED_PAGES:
        return [f"{where}: under names no page of view.pages: {under}"]
    if page.get("group") in ("work", "day"):
        return [f"{where}: under and group work or day exclude each other"]
    if parent.get("group") in ("work", "day"):
        return [f"{where}: under: {under} has no tab of its own (group work or day)"]
    if "under" in parent:
        return [f"{where}: under: {under} stands under {parent['under']} itself, one level only"]
    return []


def page_section_ids(view: dict) -> list:
    """(page number, section id) for every section `view.pages` names."""
    out = []
    for n, page in enumerate(view.get("pages") if isinstance(view.get("pages"), list) else [], 1):
        for entry in (page.get("sections") if isinstance(page, dict) and isinstance(page.get("sections"), list) else []):
            sid = entry if isinstance(entry, str) else entry.get("id") if isinstance(entry, dict) else None
            if isinstance(sid, str):
                out.append((n, sid))
    return out


def labels_for(language: str | None) -> dict:
    """The default words of a language: German for de..., English for everything else."""
    return LABEL_TABLES["de" if str(language or "").lower().startswith("de") else "en"]


def _labels(view: dict, language: str | None = None) -> dict:
    """The profile's words over the defaults of its language; a label that would not format keeps the default."""
    out = dict(labels_for(language))
    given = view.get("labels") if isinstance(view.get("labels"), dict) else {}
    for key, text in given.items():
        if key not in LABELS or not isinstance(text, str):
            continue
        try:
            if _fields(text) <= _fields(LABELS[key]):
                out[key] = text
                if f"{key}_one" in LABELS and f"{key}_one" not in given:
                    out[f"{key}_one"] = text   # a profile's own plural without a singular is used for one as well
        except ValueError:
            pass
    return out


def _count(labels: dict, key: str, n: int) -> str:
    """A counted label, with its singular for exactly one when the labels carry one."""
    return labels.get(f"{key}_one", labels[key]).format(n=n) if n == 1 else labels[key].format(n=n)


# ---------------------------------------------------------------- time

def _when(value):
    """ISO date or datetime as a naive local datetime; a bare date is midnight."""
    if not value:
        return None
    text = str(value).strip()
    try:
        when = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            when = dt.datetime.combine(dt.date.fromisoformat(text[:10]), dt.time())
        except ValueError:
            return None
    if when.tzinfo is not None:
        when = when.astimezone().replace(tzinfo=None)
    return when


def _has_time(value) -> bool:
    return bool(value) and len(str(value)) > 10


def _fmt_when(value, now: dt.datetime, labels: dict) -> str:
    when = _when(value)
    if when is None:
        return str(value)
    day = (labels["today"] if when.date() == now.date() else
           labels["tomorrow"] if when.date() == now.date() + dt.timedelta(days=1) else f"{when:%d.%m}")
    return f"{day} {when:%H:%M}" if _has_time(value) else day


def _hm(value: str) -> int:
    h, m = value.split(":")
    return int(h) * 60 + int(m)


def _clock(minutes: int) -> str:
    minutes = max(0, min(minutes, 24 * 60 - 1))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _events(raw: list, now: dt.datetime) -> list:
    """Timed events as (start, end, title), sorted by time; no end = 30 minutes."""
    out = []
    for e in raw:
        start = _when(e.get("start"))
        if start is None or not _has_time(e.get("start")):
            continue
        end = _when(e.get("end")) if _has_time(e.get("end")) else None
        if end is None or end <= start:
            end = start + dt.timedelta(minutes=30)
        out.append((start, end, str(e.get("title") or "")))
    return sorted(out, key=lambda e: e[0])


def _today(events: list, now: dt.datetime) -> list:
    """Events overlapping today, as minute ranges clipped to today."""
    day0 = dt.datetime.combine(now.date(), dt.time())
    day1 = day0 + dt.timedelta(days=1)
    out = []
    for start, end, title in events:
        if start < day1 and end > day0:
            s = max(start, day0)
            e = min(end, day1)
            out.append((int((s - day0).total_seconds() // 60), int((e - day0).total_seconds() // 60), title))
    return out


# ---------------------------------------------------------------- build

def _matches(when: dict, item: dict) -> bool:
    for field, want in when.items():
        have = item.get(field)
        wants = want if isinstance(want, list) else [want]
        if isinstance(have, list):
            if not any(w in have for w in wants):
                return False
        elif have not in wants:
            return False
    return True


def _bucket_cfg(view: dict, language: str | None = None) -> tuple:
    """(shown bucket configs in order, ids hidden). No list = all four in the default order, titled in the
    profile's language. A listed `drop` (an older profile) shows nothing: its rows stand in the four. A
    bucket's `options` are ignored: every bucket takes the same four answers (lib/answers.py)."""
    listed = view.get("buckets")
    if not isinstance(listed, list) or not any(isinstance(b, dict) and b.get("id") in BUCKETS for b in listed):
        listed = [{"id": b} for b in BUCKETS]
    titles = BUCKET_TITLES["de" if str(language or "").lower().startswith("de") else "en"]
    shown = []
    for b in listed:
        if isinstance(b, dict) and b.get("id") in BUCKETS:
            shown.append({"id": b["id"], **DEFAULT_BUCKETS[b["id"]], "title": titles[b["id"]],
                          **{k: v for k, v in b.items() if k not in ("id", "options")}})
    ids = [b["id"] for b in shown]
    return shown, [b for b in BUCKETS if b not in ids]


def _shortened(short: str, full: str) -> bool:
    """`short` is `full` cut off with an ellipsis (a tab label such as "A2A: Anfragen an den…")."""
    stem = short[:-1] if short.endswith("…") else short[:-3] if short.endswith("...") else None
    return bool(stem) and len(full) > len(stem) and full.startswith(stem.rstrip())


def _short(text, limit: int) -> str:
    """At most `limit` characters, marked with an ellipsis; cut at a word when the text has one."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    # A clause that ends in the second half says more than the same text cut at a word inside the next one.
    clause = max(cut.rfind(sep) for sep in (", ", "; ", ": ", ". "))
    if clause >= limit // 2:
        return cut[:clause].rstrip(" ,;:") + "…"
    if " " in cut and not text[limit - 1].isspace():
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:") + "…"


def _topic(text, limit: int = 40) -> str:
    """What a long title is about: the words before its first colon when they say enough, else the title cut short.
    A title is often a whole sentence ("Portal redesign: everything it should do one day"); a row beside it wants
    the name, and a sentence cut off in the middle names nothing."""
    text = " ".join(str(text or "").split())
    head = text.split(": ", 1)[0]
    return head if TOPIC_MIN <= len(head) <= limit else _short(text, limit)


def _plain_stamps(title, now: dt.datetime, labels: dict) -> str:
    """A machine's `2026-11-02 16:30` in a title, the way a person says it: "tomorrow 16:30"."""
    return STAMP.sub(lambda m: _fmt_when(f"{m[1]}T{m[2]}", now, labels), str(title or ""))


def _settled_key(row: dict) -> str | None:
    """The key the cockpit records a decision under (bridge_cockpit.model.row_key), for the row's own kind."""
    if row.get("inbox_id"):
        return f"inbox:{row['inbox_id']}"
    if row.get("task"):
        return f"task:{row['task']}"
    return f"ref:{row['ref']}" if row.get("ref") else None


def _days_since(value, now: dt.datetime):
    when = _when(value)
    return (now.date() - when.date()).days if when else None


def _item_key(sid, iid) -> str:
    iid = str(iid)
    return f"item:{iid}" if GLOBAL_ID.match(iid) else f"item:{sid}:{iid}"


def _you(profile: dict) -> set:
    """The names that mean the reader in a task's `next.who`: me, you, self, the profile's `for` and the person"""
    return set(WHO_YOU) | {str(profile[k]).lower() for k in ("for", "_person") if profile.get(k)}


def _task_next(item: dict) -> dict:
    """A task item's `next:` as a mapping; a bare text is its `what`, anything else none"""
    nxt = item.get("next")
    return {"what": nxt} if isinstance(nxt, str) else nxt if isinstance(nxt, dict) else {}


# the words that join the names of a step's `who` ("Sam und Kim", "me, Ana & Ben", "sam+kim")
WHO_JOIN = re.compile(r"\s*(?:,|&|\+|/|\band\b|\bund\b)\s*", re.IGNORECASE)


def _is_bridge(who) -> bool:
    """Whether a `who` (a task step's, the one an inbox item is put off waiting on) names the Bridge: bridge, agent,
    ai, also as "the Bridge" or "die Bridge" and in any case"""
    bare = re.sub(r"^(?:the|die|der|das)\s+", "", str(who or "").strip().lower())
    return bare in WHO_BRIDGE


def task_who(item: dict, you) -> dict:
    """Who has a task's next move, the one rule Work's buckets and the taskboard's columns share: blocked
    (`blocked_by`, task.py wait) waits on that, with its look-again day; a step for the Bridge is the Bridge's; a
    step for you (no `who`, or one of `you`) is yours, also where `who` names you among others (WHO_JOIN), its
    `who` then the others, the Bridge left out; a step for anyone else waits on them, until its check-in day; no
    step at all is "none". {lane: me | bridge | waiting | none, who, until}"""
    nxt = _task_next(item)
    if item.get("blocked_by"):
        return {"lane": "waiting", "who": _text(item["blocked_by"]) or None, "until": _text(item.get("quiet_until")) or None}
    if not nxt.get("what"):
        return {"lane": "none", "who": None, "until": None}
    who = str(nxt.get("who") or "me").lower()
    if _is_bridge(who):
        return {"lane": "bridge", "who": None, "until": None}
    if who in you:
        return {"lane": "me", "who": None, "until": None}
    names = [n for n in WHO_JOIN.split(_text(nxt.get("who"))) if n]
    if len(names) > 1 and any(n.lower() in you for n in names):
        bare = lambda n: re.sub(r"^(?:the|die|der|das)\s+", "", n.lower())   # "the Bridge" is the Bridge
        others = [n for n in names if n.lower() not in you and bare(n) not in WHO_BRIDGE]
        return {"lane": "me", "who": ", ".join(others) or None, "until": None}
    return {"lane": "waiting", "who": _text(nxt.get("who")) or None, "until": _text(nxt.get("check")) or None}


def in_sight_deferred(on, check=False) -> bool:
    """Whether an inbox item put off stays in sight in a bucket: one with someone until a check-in day (With …, inbox.py
    defer --on --check) waits on them, one put off to the Bridge is the Bridge's. Any other Later is out of sight until
    its day, tomorrow too, also one that keeps the person it waits on (Later on a waiting point, defer --on without
    --check), and counted as later (briefing.py aside_counts; round 2 of the four answers: it stood on in Waiting)"""
    return bool(on) and (check is True or _is_bridge(on))


def _rows(result: dict, profile: dict, view: dict, labels: dict, now: dt.datetime) -> dict:
    sections_cfg = {}
    for s in profile.get("sections") or []:
        if isinstance(s, dict):
            sections_cfg[str(s.get("id") or s.get("kind"))] = s
    marks = marks_of(view)
    mutes = [m for m in (profile.get("mutes") or []) if isinstance(m, dict) and isinstance(m.get("when"), dict)]
    you = _you(profile)
    horizon = now.date() + dt.timedelta(days=_int(view.get("lookahead_days"), 1))
    nudge_days = DEFAULT_BUCKETS["waiting"]["nudge_after_days"]
    for b in view.get("buckets") or []:
        if isinstance(b, dict) and b.get("id") == "waiting":
            nudge_days = _int(b.get("nudge_after_days"), nudge_days, 1)

    out = {"rows": {}, "order": [], "hygiene": [], "tend": [], "no_next": [], "muted": 0, "settled": 0, "events": [], "workplace": None,
           "away": [],
           "activity": [], "boards": [], "clear": [], "status": [],
           # view.rest (_rest): the points named once today, the resting ones, the record to keep, held on a free day
           "announce": [], "rest": None, "seen": None, "rest_held": 0}

    def tend(kind: str, text: str, **facts) -> None:
        # a housekeeping line: its text for the terminal, its kind and facts for a page that words it (`tend`)
        out["hygiene"].append(text)
        out["tend"].append({"kind": kind, "text": text, **facts})

    def items_of(s):
        # Every item of a section (its `all`), past its own `max:` too: the buckets sort every point, and the view's
        # max_items cuts what is printed. Round 1 of the four answers: an item past `max:` stood as the advice
        # "waits on you since ..." in another bucket, and which items fell past it moved with every unrelated answer
        every = s.get("all")
        return every if isinstance(every, list) else s.get("items") or []

    def muted(sid, item):
        return any(m.get("section") == sid and _matches(m["when"], item) for m in mutes)

    def usable(s):
        return s.get("status") == "ok" and sections_cfg.get(s.get("id"), {}).get("bucket") != "none"

    # First pass: what the advice says about tasks. A quiet task stays in its own bucket and is marked as resting
    # for its days (the bucket "park or drop" is gone, 21.11.2026); its advice stands alone only without a task row.
    quiet: dict = {}            # task -> the days it rests (None when the advice does not say)
    quiet_titles: dict = {}     # a quiet task's own title, from its tasks section (the advice names it in a sentence)
    blocked = set()
    for s in result.get("sections") or []:
        if s.get("kind") != "advise" or not usable(s):
            continue
        for item in items_of(s):
            if muted(s["id"], item):
                continue
            if item.get("check") == "quiet" and item.get("task"):
                quiet[item["task"]] = item.get("days") if _pos_int(item.get("days")) else None
            if item.get("check") == "blocked" and item.get("task"):
                blocked.add(item["task"])

    def add(key, row):
        if key in out["rows"]:
            have = out["rows"][key]
            for sid in row["sources"]:
                if sid not in have["sources"]:
                    have["sources"].append(sid)
            # A section's own `bucket:` is the person's word and wins; otherwise the
            # more urgent reading of the same thing wins over profile order.
            if (row["forced"], -URGENCY[row["bucket"]]) > (have["forced"], -URGENCY[have["bucket"]]):
                have["bucket"], have["forced"] = row["bucket"], row["forced"]
            have["rank"] = min(have["rank"], row["rank"])
            have["why"] += [w for w in row["why"] if w not in have["why"]]
            for k in ("due", "nudge", "estimate", "inbox_id", "inbox_state", "inbox_key", "created", "gate", "urgency", "priority",
                      "has_action", "mark", "area", "origin_raw", "inbox_kind", "origin_provider", "about_task", "about_kind",
                      "ref", "url"):
                if row.get(k) and not have.get(k):
                    have[k] = row[k]
            if have.get("filed") and not row.get("filed"):
                have["title"] = row["title"]   # the source's wording today, not the day it was filed
                have["filed"] = False
            elif _shortened(have["title"], row["title"]):
                have["title"] = row["title"]   # a short tab label gives way to the full title of the same thing
            have["new"] = have["new"] or row["new"]
            have["changed"] = have["changed"] or row["changed"]
            return
        out["rows"][key] = row
        out["order"].append(key)

    # the kind and provider of each section, so a row says where it came from (cockpit origin.py)
    kinds_of = {s.get("id"): (s.get("kind"), s.get("provider")) for s in result.get("sections") or [] if isinstance(s, dict)}

    def row(sid, item, bucket, title, why=(), rank=5, **extra):
        kind, provider = kinds_of.get(sid, (None, None))
        r = {"title": str(title or ""), "bucket": bucket, "forced": sid in forced_ids,
             "mark": mark_for(marks, title, item),
             "why": [w for w in why if w], "sources": [sid],
             "rank": rank, "url": item.get("url"), "task": item.get("task"), "new": bool(item.get("new")),
             "changed": bool(item.get("changed")),
             "origin_section_kind": kind, "origin_provider": item.get("tracker") or provider}
        if _pos_int(item.get("estimate_min")):
            r["estimate"] = item["estimate_min"]
        if item.get("stream") is True:
            # a stream's row says so: its Done is done for this time, its Obsolete ends it (answers.effect; round 4:
            # "3 erledigt" on a stream gave task.py close, which a stream refuses)
            r["stream"] = True
        return {**r, **extra}

    carried = []      # advice that only stands when no other row carries it
    collisions = []   # calendar collisions: reasons on the inbox item they are about (below)
    # every inbox item by its id, also of a section out of the buckets (bucket: none): a collision names its item
    inbox_items = {str(i.get("id")): i for s in result.get("sections") or [] if s.get("kind") == "inbox"
                   and s.get("status") == "ok" for i in items_of(s) if isinstance(i, dict)}
    forced_ids = {sid for sid, c in sections_cfg.items() if c.get("bucket") in BUCKETS}
    # whose step each task's next is (task_who): an inbox report about a task someone else has waits on them (18.12.2026:
    # "Bob sends the contract, the resolution is missing" stood in Do, its task said next.who bob)
    task_lanes: dict = {}
    for s in result.get("sections") or []:
        if s.get("kind") == "tasks" and s.get("status") == "ok":
            for t in items_of(s):
                if isinstance(t, dict) and t.get("id"):
                    lane = task_who(t, you)
                    task_lanes[str(t["id"])] = {**lane, "who": _text(_task_next(t).get("who")) or lane["who"]}
    for s in result.get("sections") or []:
        sid, kind = s.get("id"), s.get("kind")
        if sid in SETUP_SECTIONS:      # the cockpit's Setup page says itself when it fails; the briefing never
            continue
        cfg = sections_cfg.get(sid, {})
        # the kinds without status rows of their own still get one when they cannot run on this machine: a calendar
        # skipped for want of icalBuddy was otherwise just missing, with no word why (18.10.)
        quiet_kind = kind in ("calendar", "activity", "commits", "workplace", "advise")
        if s.get("status") in ("error", "skipped") and not (quiet_kind and s.get("left_out")):
            out["status"].append({"title": s.get("title") or sid, "status": s["status"],
                                  "reason": s.get("reason", ""),
                                  "health": sections_cfg.get(sid, {}).get("report_ok") is True,
                                  **({"left_out": True} if s.get("left_out") else {})})
        if s.get("status") == "error":
            tend("error", labels["error"].format(title=s.get("title") or sid, reason=s.get("reason", "")),
                 title=s.get("title") or sid, reason=s.get("reason", ""))
            continue
        if not usable(s):
            continue
        forced = cfg.get("bucket") if cfg.get("bucket") in BUCKETS else None
        if kind not in ("calendar", "activity", "commits", "workplace", "advise"):
            title = s.get("title") or sid
            if title == sid:
                title = str(sid).replace("-", " ").capitalize()
            n = sum(1 for i in items_of(s) if not muted(sid, i) and i.get("state") not in ("done", "removed"))
            out["status"].append({"title": title, "count": n, "health": cfg.get("report_ok") is True, "sid": sid})
            # issues assigned to you that no task tracks: counted over every row, not only the capped ones
            untracked = sum(1 for i in s.get("all") or items_of(s) if i.get("untasked") is True and not muted(sid, i))
            if untracked:
                tend("untasked", labels["untasked"].format(title=title, n=untracked), title=title, n=untracked)
        if cfg.get("report_ok") is True and not any(
                not muted(sid, i) and i.get("state") not in ("done", "removed") for i in items_of(s)):
            # Green says so: an empty source is otherwise indistinguishable from one that never ran.
            out["clear"].append(labels["all_clear"].format(title=s.get("title") or sid))
        if kind == "calendar":
            out["events"] += items_of(s)
            continue
        if kind == "activity":
            continue
        if kind == "commits":
            # What moved, not what to do: one block of sparklines, never a bucket.
            # One block per section, titled by its own window.
            rows = items_of(s)
            days = len(rows[0].get("counts") or []) if rows else _int(s.get("days") or cfg.get("days"), 7, 1)
            if rows:
                out["activity"].append({"days": days or 7, "rows": rows})
            if s.get("skipped"):
                tend("repos_skipped", labels["repos_skipped"].format(n=len(s["skipped"]), names=", ".join(s["skipped"])),
                     n=len(s["skipped"]), names=list(s["skipped"]))
            continue
        if s.get("summary"):
            # a repository of repo_issues has no number: its slug tells it apart (two of one owner are two)
            key = lambda b: b.get("slug") if b.get("number") is None else (b.get("org"), b.get("number"))  # noqa: E731
            have = {key(b) for b in out["boards"]}
            for b in s["summary"]:
                if isinstance(b, dict) and b.get("open") and key(b) not in have:
                    out["boards"].append(b)
                    have.add(key(b))
        if kind == "workplace":
            for i in items_of(s):
                if i.get("state") == "asks" and i.get("tab_ref"):
                    # an agent tab that asks in a dialog: yours today, answered in the tab (answers.effect kind tab)
                    add(f"tab:{i['tab_ref']}", row(sid, i, "do", labels["tab_asks"].format(name=_short(i.get("title"), 60)),
                                                   (), 0, tab_ref=str(i["tab_ref"])))
            tabs = [i for i in items_of(s) if i.get("state") not in ("warning", "asks")]
            for i in items_of(s):
                if i.get("state") == "warning":
                    tend("note", str(i.get("title")))
            if tabs:
                out["workplace"] = labels["workplace"].format(
                    n=len(tabs), new=sum(1 for t in tabs if t.get("state") == "new"),
                    resume=sum(1 for t in tabs if t.get("state") == "resume"),
                    open=sum(1 for t in tabs if t.get("state") == "open"))
            continue
        for item in items_of(s):
            if muted(sid, item):
                out["muted"] += 1
                continue
            iid = str(item.get("id"))
            if kind == "inbox":
                back = _when(item.get("until")) if item.get("state") == "deferred" else None
                if back is not None and back.date() > now.date() and cfg.get("deferred") != "all" \
                        and not in_sight_deferred(item.get("waiting_on"), item.get("check")):
                    # put off to a day is out of sight until that day, also within the lookahead: counted as later
                    # (round 1 of the four answers: the cockpit hid it, the printed briefing kept it in Do)
                    out["away"].append({"key": f"inbox:{iid}", "until": str(item.get("until"))[:10]})
                    continue
                due = _when(item.get("due"))
                why = []
                own = forced           # the section's forced bucket, unless the item is no row of it
                who_until: dict = {}
                lane = task_lanes.get(str(item.get("task") or "")) or {}
                if item.get("state") == "deferred":
                    back = _when(item.get("until"))
                    if back:
                        why.append(labels["back_on"].format(date=f"{back:%d.%m}"))
                if item.get("due"):
                    why.append(labels["due"].format(when=_fmt_when(item["due"], now, labels)))
                if item.get("gate") == "only-you":
                    why.append(labels["only_you"])
                soon = due is not None and due.date() <= horizon
                title = _plain_stamps(item.get("title"), now, labels)
                if item.get("state") == "deferred":
                    # put off is put off, also when only you can do it: it stands in Do when its date says so. Put off
                    # waiting on the Bridge is the Bridge's to do (delegate), unless only you can take its next click
                    # (a login, a send): then it is yours (do). It never waits on others (21.11.2026, 8 such rows did)
                    on_bridge = _is_bridge(item.get("waiting_on"))
                    bucket = "do" if soon or (on_bridge and item.get("gate") == "only-you") else "delegate" if on_bridge \
                        else "waiting" if item.get("waiting_on") else "plan"
                    if on_bridge and forced == "waiting":
                        # a section of what waits on others (deferred: runs, bucket: waiting) holds no row that waits
                        # on the Bridge itself: 8 of them stood under Waiting on others on 21.11.2026
                        own = None
                    who_until = {"who": item.get("waiting_on"), "until": item.get("until")}
                    if bucket == "waiting":
                        why.insert(0, labels["with"].format(who=item["waiting_on"]))
                elif item.get("state") == "approved" and item.get("gate") != "only-you":
                    # a yes given (inbox.py approve, the cockpit's Yes) is the Bridge's to run, never asked again in Do
                    # (round 2 of the cockpit simulation, 21.11.2026: "1 yes" stood after the yes); an only-you item
                    # stays yours, since no runner executes it
                    bucket = "delegate"
                elif item.get("waits_for") is True:
                    # filed for when something has happened (inbox.py waits_for): it asks nobody yet, and says so
                    # instead of stating the hoped-for outcome as a fact (29.10.)
                    bucket, title = "waiting", labels["waiting_for"].format(title=title)
                elif art_of_kind(item.get("kind")) == "report" and lane.get("lane") == "waiting":
                    # a report about a step someone else takes asks nothing of you: it waits on them, with their name
                    bucket = "waiting"
                    who_until = {"who": lane.get("who"), "until": lane.get("until")}
                    if lane.get("who"):
                        why.insert(0, labels["with"].format(who=lane["who"]))
                elif item.get("kind") in ("finding", "result") and item.get("urgency") not in ("now", "today") \
                        and not soon and item.get("gate") != "only-you":
                    # a report asks nobody: what can wait is the Bridge's to look at first, not your plan (07.11.)
                    bucket = "delegate"
                else:
                    # an ask only you can answer (gate only-you) is yours today, with a day or without one (round 2 of
                    # the four answers: such a decision stood in Plan); an idea asks nobody
                    # a report whose last step only you take (sign, send) too (round 3: it stood in Plan)
                    mine = item.get("gate") == "only-you" and art_of_kind(item.get("kind")) in ("ask", "report")
                    bucket = "do" if item.get("urgency") in ("now", "today") or soon or mine else "plan"
                rank = 0 if item.get("urgency") == "now" else 1 if soon else 2
                # An item the briefing filed from a tracker row is that row: one line, not two. So is an item filed
                # by "ask about this row" on a tracker row (the cockpit's `ask:<owner/repo#n>`).
                key = f"inbox:{iid}"
                filed = str(item.get("key") or "").split(":", 3)
                if filed[0] == "briefing" and len(filed) == 4:
                    key = _item_key(filed[2], filed[3])
                elif filed[0] == "ask" and GLOBAL_ID.match(str(item.get("key"))[4:]):
                    key = _item_key(sid, str(item.get("key"))[4:])
                add(key, row(sid, item, own or bucket, title, why, rank, due=item.get("due"), forced=own is not None,
                             filed=key != f"inbox:{iid}", inbox_id=iid, gate=item.get("gate"),
                             urgency=item.get("urgency"), has_action=bool(item.get("has_action")),
                             **who_until,
                             inbox_state=item.get("state"), inbox_key=item.get("key"),
                             # the area it was given (inbox.py area, or the router on add); a task's area wins later
                             area=item.get("area") or None,
                             # who filed it (inbox.py `from`) and what it is (decision, finding ...): the page names both
                             origin_raw=item.get("from") or None, inbox_kind=item.get("kind") or None,
                             # what a person sees it as (ask, report, idea): only an ask counts as "for you"
                             art=art_of_kind(item.get("kind")),
                             # an inbox item's changed_at is when it was filed (briefing.py sec_inbox: item.created)
                             created=item.get("changed_at") or None))
            elif kind == "advise":
                check = item.get("check")
                if check == "wip":
                    tend("note", str(item.get("title")))
                elif check == "quiet":
                    carried.append((sid, item, forced))
                elif check == "collision":
                    collisions.append((sid, item, forced))
                elif check in ("blocked", "waiting", "due"):
                    carried.append((sid, item, forced))
                else:
                    add(f"advise:{iid}", row(sid, item, forced or "plan", item.get("title")))
            elif kind == "tasks":
                if iid in quiet:
                    quiet_titles[iid] = str(item.get("title") or "").strip()
                nxt = _task_next(item)
                lane = task_who(item, you)["lane"]
                age = _days_since(item.get("changed_at"), now)
                if lane == "none":
                    out["no_next"].append(iid)
                elif item.get("blocked_by") and (_when(item.get("quiet_until")) or now).date() > now.date():
                    # put off to a day while it waits (Later on a waiting task, task.py wait --until): out of sight
                    # until that day and counted as later, as an inbox item put off is (round 2 of the four answers)
                    out["away"].append({"key": f"task:{iid}", "until": str(item.get("quiet_until"))[:10]})
                    continue
                elif item.get("blocked_by"):
                    age = _days_since(item.get("blocked_since"), now) if item.get("blocked_since") else age
                    why = [labels["waiting_days"].format(n=age) if age is not None else "",
                           _short(item["blocked_by"], 60)]
                    nudge = iid in blocked or (age is not None and age >= nudge_days)
                    look = _when(item.get("quiet_until"))
                    if look is not None:
                        # "runs on" (task.py wait): quiet until the day it names, from that day on it asks
                        why.append(labels["look_again"].format(when=_fmt_when(item["quiet_until"], now, labels)))
                        nudge = look.date() <= now.date()
                    add(f"task:{iid}", row(sid, item, forced or "waiting", item.get("title"), why, 3, nudge=nudge,
                                           task=iid, priority=item.get("priority"), origin_raw=item.get("origin"),
                                           waiting_days=age))
                else:
                    due = _when(nxt.get("due"))
                    # the row is named by its task (its H1) and says its step apart: a name glued to a step stood
                    # twice on the cockpit's card and cut the topic at its first colon (#605, undone in stage 4)
                    why = [labels["next_step"].format(what=_short(nxt["what"], 80))]
                    if nxt.get("due"):
                        why.append(labels["due"].format(when=_fmt_when(nxt["due"], now, labels)))
                    extra = {"task": iid, "due": nxt.get("due"), "priority": item.get("priority"), "origin_raw": item.get("origin")}
                    if _pos_int(nxt.get("estimate_min")):
                        extra["estimate"] = nxt["estimate_min"]
                    if lane == "bridge":
                        bucket = "delegate"
                    elif lane == "me":
                        bucket = "do" if due is not None and due.date() <= horizon else "plan"
                    else:
                        bucket = "waiting"
                        extra["who"] = str(nxt.get("who"))
                        why = [labels["with"].format(who=nxt.get("who")),
                               labels["waiting_days"].format(n=age) if age is not None else ""] + why
                        extra["nudge"] = age is not None and age >= nudge_days
                        extra["waiting_days"] = age
                    # your own next step outranks a card nobody has looked at (OWN_RANK)
                    add(f"task:{iid}", row(sid, item, forced or bucket, item.get("title"), why,
                                           1 if bucket == "do" else 3, step=nxt["what"], **extra))
            else:   # tracker, command
                state = item.get("state")
                if state in ("done", "removed"):
                    continue
                if item.get("others") is True:
                    # a teammate's board card (github-work, cards: all): on its page only, never a row of Work
                    continue
                if item.get("category") == "qa" or state == "review":
                    bucket = "do"
                elif state == "blocked":
                    bucket = "waiting"
                else:
                    bucket = "plan"
                label = item.get("raw_state") or state
                bucket = forced or bucket       # a section's `bucket: do` ranks as do too
                add(_item_key(sid, iid), row(sid, item, bucket, item.get("title"),
                                             [iid, str(label) if label else ""], 2 if bucket == "do" else 4,
                                             ref=iid, about_task=item.get("about_task"), about_kind=item.get("about_kind"),
                                             category=str(label) if label and not re.search(r"[\s\d]", str(label)) else None))

    # A collision is a reason on the point it is about, never a row of its own per event: one row per collision made
    # the same inbox item stand three times in Do, each numbered as its task (22.11.2026). Its item's own row takes
    # the reasons and stands in Do; without one (its section past the buckets, bucket: none) the item stands once.
    for sid, item, forced in collisions:
        parts = str(item.get("id") or "").split(":")
        subject = str(item.get("inbox") or (parts[2] if len(parts) > 2 else ""))
        events = [e for e in item.get("events") or () if isinstance(e, dict) and e.get("title")]
        why = [labels["collides_with"].format(event=_short(e["title"], 60), start=e.get("start") or "", end=e.get("end") or "")
               for e in events] or [labels["collides"]]
        if not INBOX_ID_LIKE.match(subject):
            add(f"advise:{item.get('id')}", row(sid, item, forced or "do", item.get("title"), why, 0))
            continue
        have = next((k for k in out["order"] if out["rows"][k].get("inbox_id") == subject), None)
        if have is not None:
            add(have, row(sid, item, forced or "do", out["rows"][have]["title"], why, 0, inbox_id=subject))
            continue
        own = inbox_items.get(subject) or {}
        title = _plain_stamps(own.get("title") or item.get("item") or item.get("title"), now, labels)
        add(f"inbox:{subject}", row(sid, {**item, **own}, forced or "do", title, why, 0, due=own.get("due"),
                                    inbox_id=subject, gate=own.get("gate"), urgency=own.get("urgency"),
                                    has_action=bool(own.get("has_action")), inbox_state=own.get("state"),
                                    inbox_key=own.get("key"), area=own.get("area") or None,
                                    origin_raw=own.get("from") or None, inbox_kind=own.get("kind") or None,
                                    art=art_of_kind(own.get("kind")) if own else None,
                                    created=own.get("changed_at") or None))

    # blocked / waiting / due advice repeats what a task or inbox row already says;
    # it stands on its own only when no such row is in the view.
    told = set()
    for sid, item, forced in sorted(carried, key=lambda c: c[1].get("check") != "due"):    # "due" says the most
        check = item.get("check")
        if check == "quiet":
            # a quiet task without a row of its own (no tasks section, or no next step): the advice is its row,
            # yours without a day; with a row the task carries the mark itself (below)
            slug = item.get("task")
            if f"task:{slug}" not in out["rows"]:
                # named by the task's own title (round 2 had the advice as the title on the card, the list and the
                # toast); beside it only the quiet mark "resting for N days" (below), never a question to answer
                title = str(item.get("title") or "")
                own = quiet_titles.get(slug)
                if own and title.startswith(own):
                    title = own
                add(f"task:{slug}", row(sid, item, forced or "plan", title, (), 5, task=slug))
            continue
        subject = str(item.get("id") or "").split(":", 2)[-1]
        carrier = f"task:{item.get('task')}" if check == "blocked" else f"inbox:{subject}"
        if carrier in out["rows"] or carrier in told:
            continue
        told.add(carrier)
        # an item urgent now or today is yours today, as its own row would be (the inbox rule above)
        bucket = {"blocked": "waiting", "due": "do",
                  "waiting": "do" if item.get("urgency") in ("now", "today") else "plan"}[check]
        # the inbox item a waiting or due advice stands for where the item itself is not in the view (past its
        # section's `max:`): a cockpit pass, which reads that item, gives it this row's number and bucket (_row_ident)
        about = {"advise_inbox": subject} if check in ("waiting", "due") and INBOX_ID_LIKE.match(subject) else {}
        add(f"advise:{item.get('id')}", row(sid, item, forced or bucket, item.get("title"), (), 2, **about))
    # a resting task says so beside its own title, in whichever bucket its next step puts it
    for slug, days in quiet.items():
        have = out["rows"].get(f"task:{slug}")
        if have is not None:
            have["resting"] = days or True
            said = _count(labels, "resting", days) if days else None
            if said and said not in have["why"]:
                have["why"].append(said)
    # what an agent of the cockpit works on since Do it (the cockpit's running record, briefing.py running_record) is
    # the Bridge's: it stands in I'll do, marked as running and resting no more, as the cockpit shows it (round 3: the
    # cockpit had it in I'll do, the printed briefing in Do or in Plan "resting for 55 days")
    running = {k for k in (result.get("running") or ()) if isinstance(k, str)}
    for key in out["order"]:
        have = out["rows"][key]
        if running and _settled_key(have) in running and "delegate" in BUCKETS:
            have["bucket"], have["running"] = "delegate", True
            have.pop("resting", None)
            rest_words = labels["resting"].split("{n}")[0]
            have["why"] = [w for w in have["why"] if not (rest_words and str(w).startswith(rest_words))]
            if labels["running"] not in have["why"]:
                have["why"].insert(0, labels["running"])
    _drop_settled(out, result.get("settled"), now)
    _rest(out, result, profile, view, labels, now, inbox_items, kinds_of)
    _fold(out, view, labels)
    return out


def _settled_keys(record, now: dt.datetime) -> set:
    """The keys a settled record (briefing.py settled_record) keeps out today: marked done or not doing, or put off
    past today"""
    if not isinstance(record, dict):
        return set()
    gone, today = set(record.get("dismissed") or ()), f"{now:%Y-%m-%d}"
    return gone | {k for k, until in (record.get("hidden") or {}).items() if str(until) > today}


def _drop_settled(out: dict, record, now: dt.datetime) -> None:
    """What the person settled in the cockpit stays settled here. `record` comes only with a printed briefing
    (briefing.py settled_record): the cockpit builds without it, it keeps its own record and its Show again."""
    if not isinstance(record, dict):
        return
    gone = _settled_keys(record, now)
    for key in [k for k in out["order"] if _settled_key(out["rows"][k]) in gone]:
        sources = out["rows"].pop(key)["sources"]
        out["order"].remove(key)
        out["settled"] += 1
        for st in out["status"]:       # the status line counts what is open, so it drops out of the count too
            if st.get("sid") in sources and st.get("count"):
                st["count"] -= 1


def _day_of(value) -> dt.date | None:
    when = _when(value)
    return when.date() if when is not None else None


def _wake(cfg: dict, row: dict, item: dict, seen, today: dt.date, horizon: dt.date, collides: bool) -> str | None:
    """Why a resting inbox point is awake today, or None. Each reason is one the source itself can tell: a date, a
    change, a day the person put it off to, urgency now, a calendar collision, the person's own keep rule."""
    wake, early = cfg["wake"], today - dt.timedelta(days=cfg["overdue_days"])
    if any(_matches(when, item or row) for when in cfg["keep"]):
        return "keep"
    if collides:
        return "collides"
    if "now" in wake and (row.get("urgency") or item.get("urgency")) == "now":
        return "now"
    due = _day_of(row.get("due") or item.get("due"))
    if "due" in wake and due is not None and early <= due <= horizon:
        return "due"
    back = _day_of(item.get("until")) if item.get("state") == "deferred" else None
    if "back" in wake and back is not None and early <= back <= today:
        return "back"
    if "changed" in wake:
        stamp = today.isoformat()
        if row.get("changed") and not row.get("new"):
            return "changed"
        if row.get("new") and isinstance(seen, dict) and seen.get("first") not in (None, stamp):
            return "changed"        # it was out of the list and came back: that is news too
        if isinstance(seen, dict) and seen.get("woke") == stamp:
            return "changed"        # it woke earlier today: a second run the same day still shows it
    return None


def _rest(out: dict, result: dict, profile: dict, view: dict, labels: dict, now: dt.datetime, inbox_items: dict,
          kinds_of: dict) -> None:
    """view.rest: an inbox point is named once, then rests until a reason wakes it (docs/briefings.md, "Rest: name
    an inbox point once").

    Only an inbox point in Do or Plan rests; a tracker row, a task's step, an agent tab, a collision row, what the
    Bridge does and what waits on others never do. A point first seen today stands in the announce block after Do
    (one line, numbered like every row); from the next day it rests: out of the printed buckets, listed in
    `out["rest"]["asleep"]` and counted in one housekeeping line. The record of what was seen when
    (`result["seen"]`, briefing.py keeps it beside the number book) comes back as `out["seen"]`. The cockpit's pass
    (`_whole`) removes nothing: it marks the rows `asleep` or `announce` and keeps no record. A first run without a
    record lets every point rest at once, so the switch on is no flood of news."""
    cfg = rest_of(view)
    if cfg is None:
        return
    whole = bool(profile.get("_whole"))
    record = result.get("seen")
    first_run = not (isinstance(record, dict) and isinstance(record.get("items"), dict))
    known = {} if first_run else {k: v for k, v in record["items"].items() if isinstance(v, dict)}
    today = now.date()
    stamp, yesterday = today.isoformat(), (today - dt.timedelta(days=1)).isoformat()
    horizon = today + dt.timedelta(days=_int(view.get("lookahead_days"), 1))
    off = view.get("off_days") if isinstance(view.get("off_days"), dict) else {}
    off_today = WEEKDAYS[now.weekday()] in (off.get("days") or [])
    asleep, begins = [], 0
    for key in list(out["order"]):
        r = out["rows"][key]
        iid = r.get("inbox_id")
        if not iid or r["bucket"] not in ("do", "plan") or r.get("tab_ref") or r.get("running"):
            continue
        kinds = {(kinds_of.get(sid) or (None,))[0] for sid in r.get("sources") or ()}
        if kinds - {"inbox", "advise"}:
            continue        # an item filed from a tracker or command row is that row: it never rests
        item = inbox_items.get(iid) or {}
        seen = known.get(iid)
        collides = "advise" in kinds
        why = _wake(cfg, r, item, seen, today, horizon, collides)
        if why:
            known[iid] = {"first": (seen or {}).get("first") or stamp, "woke": stamp}
            continue
        if first_run:
            known[iid] = {"first": yesterday, "woke": None}
            begins += 1
            state = "asleep"
        elif seen is None or seen.get("first") == stamp:
            if seen is None and off_today:
                # a free day names nothing new: the point waits, unrecorded, for the next working day's announce
                state = "held"
            else:
                known[iid] = {"first": stamp, "woke": seen.get("woke") if seen else None}
                state = "announce"
        else:
            state = "asleep"
        if state == "asleep":
            created = _day_of(item.get("changed_at") or r.get("created"))
            touched = _day_of(item.get("touched_at")) or created
            age = (today - created).days if created else None
            idle = (today - touched).days if touched else None
            asleep.append({"inbox_id": iid, "title": r["title"], "age_days": age, "idle_days": idle,
                           "tidy": idle is not None and idle >= cfg["tidy_days"], "key": key})
        if whole:
            r["asleep" if state != "announce" else "announce"] = True
            continue
        out["rows"].pop(key)
        out["order"].remove(key)
        if state == "announce":
            r["announce"] = True
            out["announce"].append(r)
        elif state == "held":
            out["rest_held"] += 1
    out["rest"] = {"asleep": [{k: v for k, v in a.items() if k != "key"} for a in asleep],
                   "tidy_days": cfg["tidy_days"], "lift": cfg["lift"], "announce_max": cfg["announce_max"]}
    if whole:
        return
    # the record keeps what is still open; a failed inbox section did not look, so it prunes nothing
    looked = all(s.get("status") == "ok" for s in result.get("sections") or () if s.get("kind") == "inbox")
    out["seen"] = {"items": {k: v for k, v in known.items() if not looked or k in inbox_items}}

    def tend(kind: str, text: str, **facts) -> None:
        out["hygiene"].append(text)
        out["tend"].append({"kind": kind, "text": text, **facts})
    if begins:
        tend("rest_begins", labels["rest_begins"].format(n=begins), n=begins)
    if asleep:
        oldest = max((a["age_days"] or 0) for a in asleep)
        tend("asleep", labels["asleep_line"].format(n=len(asleep), days=oldest), n=len(asleep), days=oldest)
        tidy = [a for a in asleep if a["tidy"]]
        if tidy:
            tend("tidy", labels["tidy_line"].format(n=len(tidy), days=cfg["tidy_days"]), n=len(tidy),
                 days=cfg["tidy_days"], names=[a["inbox_id"] for a in tidy])


def _fold(out: dict, view: dict, labels: dict) -> None:
    """One matter, one line: the inbox line wins and what else names the same matter becomes part of it.

    29.10.: one task stood four times in a morning briefing (its inbox item, the issue its STATUS.md syncs, a
    deadline row, its own next step), and an item filed by "ask about this row" stood beside the row it asked
    about. Folded here, after every section added its rows:
      - an inbox item keyed `ask:<inbox id>` joins the line of that item (its id goes to `also_inbox`, and the line
        says "+1 question" among its reasons);
      - a tracker or command row about a task (`task` or `about_task`) joins that task's most urgent inbox line;
      - a task's own row (its next step or what blocks it) joins as a `why` note, but only when that inbox line
        stands in a bucket at least as urgent, so a next step due today never hides behind a "later" item.
    Only lines in a shown bucket take anything in: a hidden one would hide the row with it. Two inbox items of
    one task stay two lines, each is a lever of its own."""
    rows, order = out["rows"], out["order"]
    shown = {b["id"] for b in _bucket_cfg(view)[0]}

    def fold(into: str, key: str, why: list) -> None:
        have, row = rows[into], rows.pop(key)
        order.remove(key)
        have["sources"] += [s for s in row["sources"] if s not in have["sources"]]
        have["why"] += [w for w in why if w and w not in have["why"]]
        for k in ("url", "due", "ref", "about_task", "about_kind", "task"):
            if row.get(k) and not have.get(k):
                have[k] = row[k]
        if row.get("inbox_id"):
            have.setdefault("also_inbox", []).append(row["inbox_id"])
        if key.startswith("task:") and row.get("origin_section_kind") == "tasks":
            # the task's own row is part of this line now: the cockpit shows it once, as this line (round 1)
            have.setdefault("folded_tasks", []).append(key[len("task:"):])
        have["new"] = have["new"] or row["new"]
        have["changed"] = have["changed"] or row["changed"]

    by_id = {rows[k]["inbox_id"]: k for k in order if rows[k].get("inbox_id")}
    for key in list(order):
        r = rows.get(key)
        target = str((r or {}).get("inbox_key") or "")
        into = by_id.get(target[4:]) if target.startswith("ask:") else None
        if into and into != key and into in rows and rows[into]["bucket"] in shown:
            fold(into, key, [])
    for key in order:
        # the asks a line took in stand nowhere else: the line says it carries them (label also_asked)
        if rows[key].get("also_inbox"):
            rows[key]["why"].append(_count(labels, "also_asked", len(rows[key]["also_inbox"])))

    lines = {}            # task -> the key of its most urgent shown inbox line
    for key in order:
        r = rows[key]
        task = r.get("task") or r.get("about_task")
        if not r.get("inbox_id") or not task or r["bucket"] not in shown:
            continue
        best = lines.get(task)
        if best is None or (URGENCY[r["bucket"]], r["rank"]) < (URGENCY[rows[best]["bucket"]], rows[best]["rank"]):
            lines[task] = key
    if not lines:
        return
    for key in list(order):
        r = rows[key]
        if r.get("inbox_id"):
            continue
        kind = r.get("origin_section_kind")
        into = lines.get(r.get("task") or r.get("about_task") or "")
        if into is None:
            continue
        if kind in ("tracker", "command"):
            fold(into, key, r["why"])
        elif kind == "tasks" and key.startswith("task:") and URGENCY[rows[into]["bucket"]] <= URGENCY[r["bucket"]]:
            # a next-step row carries the bare step: the line it joins already says what it is about;
            # a blocked one says why it waits
            step = r.get("step")
            fold(into, key, [labels["next_step"].format(what=_short(step, 80))] if step else r["why"])


def build(result: dict, profile: dict, style: str | None = None) -> dict:
    """The view of one collected briefing: plain data, drawn by `draw`, read by an agent."""
    style = style_of(profile, style)
    view = _cfg(profile)
    labels = _labels(view, profile.get("_language"))
    now = _when(result.get("collected_at")) or dt.datetime.now()
    data = _rows(result, profile, view, labels, now)
    shown, hidden_ids = _bucket_cfg(view, profile.get("_language"))
    titles = {b["id"]: b["title"] for b in _bucket_cfg({}, profile.get("_language"))[0]} | {b["id"]: b["title"] for b in shown}

    # An info event (an `info_calendars` calendar, or one outside `own_calendars`, e.g. a family one) is
    # someone else's: it is listed, but it neither makes the reader busy nor raises a clash.
    events = _events([e for e in data["events"] if e.get("info") is not True], now)
    real = set(events)
    agenda = []
    if view.get("agenda", True) is not False:
        horizon = dt.datetime.combine(now.date() + dt.timedelta(days=_int(view.get("lookahead_days"), 1) + 1),
                                      dt.time())
        seen = set()
        for s_, e_, t_ in _events(data["events"], now):
            if e_ > now and s_ < horizon and (s_, e_, t_) not in seen:   # one event from two calendars
                seen.add((s_, e_, t_))
                agenda.append({"start": s_, "end": e_, "title": t_,
                               **({"info": True} if (s_, e_, t_) not in real else {})})
        # Overlaps as clusters: A-B-C overlapping is one decision, not three.
        cluster, reach = [], None
        for a in agenda + [None]:
            if a is not None and reach is not None and a["start"] < reach:
                cluster.append(a)
                reach = max(reach, a["end"])
                continue
            names = [c["title"] for c in cluster if not c.get("info")]
            if len(cluster) > 1:
                side = [c["title"] for c in cluster if c.get("info")]
                for c in cluster:
                    if c.get("info") or len(names) < 2:
                        others = [c_["title"] for c_ in cluster if c_ is not c]
                        c["parallel"] = ", ".join(others)
                    else:
                        c["clash"] = ", ".join(n for n in names if n != c["title"]) or c["title"]
                        if side:
                            c["parallel"] = ", ".join(side)
            if len(names) > 1:
                key = f"clash:{cluster[0]['start']:%Y%m%d%H%M}:" + "|".join(names)
                if style != "plan" and key not in data["rows"]:
                    data["rows"][key] = {
                        "title": labels["clash_row"].format(
                            first=", ".join(names[:-1]), second=names[-1],
                            when=_fmt_when(cluster[0]["start"].isoformat(timespec="minutes"), now, labels)),
                        "bucket": "do", "forced": False, "why": [], "sources": ["calendar"],
                        "rank": 0, "url": None, "task": None, "new": False, "changed": False}
                    data["order"].append(key)
            cluster, reach = ([a], a["end"]) if a is not None else ([], None)

        def day(when):
            return _fmt_when(when.date().isoformat(), now, labels)
        for a in agenda:
            tail = f"{a['end']:%H:%M}" if a["end"].date() == a["start"].date() else f"{day(a['end'])} {a['end']:%H:%M}"
            a["when"] = f"{day(a['start'])} {a['start']:%H:%M}-{tail}"
            a["start"], a["end"] = a["start"].isoformat(timespec="minutes"), a["end"].isoformat(timespec="minutes")

    rows = [data["rows"][k] for k in data["order"]]
    if not result.get("previous_at"):
        # A first run has nothing to compare with: every row would say "new".
        for r in rows:
            r["new"] = r["changed"] = False
    rows.sort(key=lambda r: (URGENCY[r["bucket"]], r["rank"], str(_when(r.get("due")) or "9999")))

    # each line once as text (the terminal) and once as its kind and facts (`tend`, a page words it itself)
    tend = list(data["tend"]) + [{"kind": "note", "text": str(n)} for n in result.get("housekeeping") or []]
    if result.get("owed"):
        tend.append({"kind": "owed", "text": labels["owed"].format(streams=", ".join(result["owed"])),
                     "names": list(result["owed"])})
    if data["no_next"]:
        tend.append({"kind": "no_next", "text": labels["no_next"].format(n=len(data["no_next"]), slugs=", ".join(data["no_next"])),
                     "n": len(data["no_next"]), "names": list(data["no_next"])})
    if data["muted"]:
        tend.append({"kind": "muted", "text": labels["muted"].format(n=data["muted"]), "n": data["muted"]})
    if data["settled"]:
        tend.append({"kind": "settled", "text": labels["settled"].format(n=data["settled"]), "n": data["settled"]})
    hidden = [r for r in rows if r["bucket"] in hidden_ids]
    if hidden:
        ids = sorted({r["bucket"] for r in hidden}, key=lambda b: URGENCY[b])
        tend.append({"kind": "hidden", "text": labels["hidden"].format(n=len(hidden), ids=", ".join(ids)),
                     "n": len(hidden), "names": ids})
    hygiene = [x["text"] for x in tend]
    visible = [r for r in rows if r["bucket"] not in hidden_ids]
    health = {st["sid"] for st in data["status"] if st.get("health") and st.get("sid")}
    for r in visible:
        r["health"] = bool(set(r.get("sources") or []) & health)
    titles_of = {s.get("id"): s.get("title") or s.get("id") for s in result.get("sections") or []}
    collapsed: list = []
    rcfg_ = view.get("report") if isinstance(view.get("report"), dict) else {}
    collapsed_n = 0
    if style in ("report", "calm") and isinstance(rcfg_.get("collapse"), list):
        # inventory (a board, a tracker) as one count: what was filed from it to the inbox still stands as a row
        for sid in rcfg_["collapse"]:
            gone = [r for r in visible if set(r.get("sources") or []) == {sid}]
            if any(s.get("id") == sid for s in result.get("sections") or []):
                collapsed.append(f"{titles_of.get(sid)} {len(gone)}")
                collapsed_n += len(gone)
            visible = [r for r in visible if not any(r is g for g in gone)]
    off = view.get("off_days") if isinstance(view.get("off_days"), dict) else {}
    off_day = 0
    if WEEKDAYS[now.weekday()] in (off.get("days") or []):
        # a free day shows what cannot wait (Do, waiting on others, a date, a warning); the rest is one count
        keep = [r for r in visible if r["bucket"] in ("do", "waiting") or r.get("due") or r.get("health")]
        off_day = len(visible) - len(keep)
        visible = keep
    off_day += data["rest_held"]     # a new inbox point a free day holds back for the next working day's announce

    plan_cfg: dict = view["plan"] if isinstance(view.get("plan"), dict) else {}
    workday: dict = plan_cfg["workday"] if isinstance(plan_cfg.get("workday"), dict) else {}
    day_start, day_end = workday.get("start", "08:00"), workday.get("end", "18:00")
    if not (isinstance(day_start, str) and HHMM.match(day_start) and isinstance(day_end, str)
            and HHMM.match(day_end) and _hm(day_start) < _hm(day_end)):
        day_start, day_end = "08:00", "18:00"

    width = view.get("width")
    out = {"style": style, "collected_at": result.get("collected_at"), "headline": None, "since": None,
           "buckets": [], "hygiene": hygiene, "tend": tend,
           # every shown bucket in profile order with its title, also an empty one: the cockpit sorts its points into
           # them (docs/bridge-cockpit.md, the buckets of Work through). A bucket has no answers of its own: every
           # point takes the four of `answers` (lib/answers.py), which the cockpit reads from here
           "bucket_defs": [{"id": b["id"], "title": b["title"]} for b in shown],
           "answers": answers.defs(profile.get("_language")),
           # what is out of sight, only counted: put off to a day, on the watch list, done or obsolete today
           # (briefing.py aside_counts; none when the caller did not count)
           "aside": _aside(result.get("aside")),
           # the same counts without the cockpit's record (aside_of_record): the cockpit adds its own on every pass
           "aside_base": _aside(result.get("aside_base")),
           "workplace": data["workplace"], "more": 0, "titles": titles,
           # put off to a day, out of sight until it (counted as later): the cockpit leaves these out of its buckets
           "away": data["away"],
           "answer_keys": view.get("answer_keys", True) is not False,
           "show_hygiene": view.get("hygiene", "bottom") != "hide",
           "color": view.get("color", "auto"), "width": width if _pos_int(width) and width >= 40 else 100,
           "labels": labels,
           "activity": data["activity"],
           "boards": data["boards"], "overview": view.get("overview", "inline"), "status": data["status"],
           "report": view.get("report") if isinstance(view.get("report"), dict) else {}, "agenda": agenda if style != "plan" else [], "clear": data["clear"],
           "collapsed": collapsed, "collapsed_n": collapsed_n, "off_day": off_day,
           "off_today": WEEKDAYS[now.weekday()] in (off.get("days") or []),
           # view.collections: rows ticked off at once by a letter ("A veraltet"); view.github: GitHub in one block
           "collections": [], "github": github_of(result, profile, now)}
    if data["rest"] is not None:
        # view.rest: the resting points (an agent may lift a few by judgment, `lift`) and, on a run that keeps it,
        # the record of what was seen when (briefing.py saves it beside the number book, never in the snapshot)
        out["rest"] = data["rest"]
        if data["seen"] is not None and not profile.get("_whole"):
            out["seen"] = data["seen"]
    if off_day or (WEEKDAYS[now.weekday()] in (off.get("days") or [])):
        out["workplace"] = None

    if view.get("headline", True) is not False:
        out["headline"] = _headline(visible, events, now, labels, day_end)
        out["headline_day"] = " · ".join(_headline_parts(visible, events, now, labels, day_end)[1])
    out["dayline"] = None
    if view.get("dayline", True) is not False and style != "brevity":
        out["dayline"] = _dayline(events, now, day_start, day_end)
    if view.get("since_last", True) is not False and result.get("previous_at"):
        prev = _when(result["previous_at"])
        if prev:
            stamp = f"{prev:%H:%M}" if prev.date() == now.date() else f"{prev:%d.%m %H:%M}"
            out["since"] = labels["since"].format(time=stamp, new=sum(1 for r in visible if r["new"]),
                                                   changed=sum(1 for r in visible if r["changed"] and not r["new"]))

    cap = _int(view.get("max_items"), 3 if style == "brevity" else 12, 1)
    if style in ("brevity", "plan"):
        # every row has its number in these styles too, in the order of the buckets the cockpit shows (round 4 of the
        # four answers: they returned before the numbers, so no card said one and "3 später" pointed at nothing). A
        # cockpit pass carries the printed numbers over (_printed_numbers numbers these styles as triage does)
        if profile.get("_whole"):
            printed, out["number_book"] = _printed_numbers(result, profile)
            for r in visible:
                got = printed.get(_row_ident(r))
                if got:
                    r["nr"] = got[0]
        else:
            whole = _capped(shown, visible, max(1, len(visible)))[0]
            out["number_book"] = _number(_tabs_last([r for b in whole for r in b["items"]]), result.get("number_book"))
    if style == "brevity":
        cap = min(cap, 3)
        pick = ([r for r in visible if r["bucket"] == "do"] +
                [r for r in visible if r["bucket"] == "waiting" and r.get("nudge")] +
                [r for r in visible if r["bucket"] in ("plan", "delegate")] +
                [r for r in visible if r["bucket"] == "waiting" and not r.get("nudge")])
        out["top"] = [{**r, "why": r["why"] or [titles[r["bucket"]]]} for r in pick[:cap]]
        out["more"] = max(0, len(visible) - len(out["top"]))
        return out

    if style == "plan":
        # The plan shows every row (laid out, meanwhile, waiting, later): nothing is "more".
        out["plan"] = _plan(visible, events, now, plan_cfg, day_start, day_end)
        return out

    # the printed run reads the same items as a cockpit pass, so every row stands in the same bucket in both
    printed, book = _printed_numbers(result, profile) if profile.get("_whole") else ({}, None)
    announce = data["announce"]
    # view.collections: a row a collection takes leaves its bucket for the collection's one line, and keeps its number
    # (numbered below over every row, as before), so "A veraltet" and "14 mach" name the same rows as the cockpit
    colls = collections_of(view) if style in ("calm", "triage", "report") else []
    taken = _taken(colls, visible + announce) if colls else {}
    out["buckets"], out["more"], out["dropped"] = _capped(shown, [r for r in visible if id(r) not in taken], cap)
    if taken:
        # the headline still counts who waits on others, also when a collection holds those rows
        out["waiting_n"] = sum(1 for r in visible if r["bucket"] == "waiting")
    if announce:
        # named once (view.rest): one block after Do, its rows numbered as every row is
        named = [r for r in announce if id(r) not in taken]
        most = (data["rest"] or {}).get("announce_max") or len(named)
        out["buckets"] = _with_announce(out["buckets"], named, most, labels)
        out["more"] += max(0, len(named) - most)
    # The number every row has in the printed briefing ("3 yes"), one rule for every renderer (numbered). A cockpit
    # pass (`_whole`, every row) numbers as the printed briefing would: the view the printed briefing builds (each
    # section within its own `max:`, the profile's own style and max_items, without what the person settled in the
    # cockpit), its numbers carried over row by row, so its cards say the briefing's number and a row the printed
    # briefing does not show says none.
    if profile.get("_whole"):
        out["number_book"] = book
        for r in visible:
            got = printed.get(_row_ident(r))
            if got:
                r["nr"] = got[0]
        out["collections"] = _collections_out(colls, visible + announce, taken)
        _by_number(out, style, result)
        return out
    # every row is numbered by its place in the whole list, also one this print leaves out past max_items: a short and
    # a long print, the cockpit's cards and the chat then name a row by one number (round 2 of the four answers: the
    # long print named the waiting rows 92 to 96, their cards said 10 to 12). A short print shows its rows with gaps
    whole = _with_announce(_capped(shown, visible, max(1, len(visible)))[0], announce, len(announce), labels)
    # calm numbers every row of every bucket as triage does (round 3: it numbered the 5 Plan and 3 I'll do rows it
    # shows, so 41 of 96 cards had no number and one row had two numbers by style); it prints a few of them
    order = ([r for b in whole for r in b["items"]] if style == "calm" else
             numbered({**out, "style": style, "buckets": whole}))
    out["number_book"] = _number(_tabs_last(order), result.get("number_book"))
    out["collections"] = _collections_out(colls, visible + announce, taken)
    _by_number(out, style, result)
    return out


def _with_announce(buckets: list, rows: list, most: int, labels: dict) -> list:
    """The buckets with the announce block (view.rest: new inbox points, named once) right after Do"""
    if not rows:
        return buckets
    block = {"id": "announce", "title": labels["announce_title"], "items": rows[:most], "total": len(rows)}
    at = next((i + 1 for i, b in enumerate(buckets) if b["id"] == "do"), 0)
    return buckets[:at] + [block] + buckets[at:]


def _tabs_last(order: list) -> list:
    """The rows in the order they are numbered: an agent tab that asks after every other row, so a tab that starts or
    stops asking moves no other row's number (the cockpit still shows it first in Do, as the print does)"""
    return [r for r in order if not r.get("tab_ref")] + [r for r in order if r.get("tab_ref")]


def _number(order: list, book) -> dict | None:
    """Number the rows in `order`, 1 first. With the day's number book (`number_book`, {row ident: nr}, briefing.py
    keeps it per profile and day) a row keeps the number it had today, and a row new today gets the next number nobody
    had: an answer moves no other row's number, so "3 do" typed from an older print still names the row it named
    (round 4 of the four answers: one Done renumbered every row after it). Returns the book with today's numbers, None
    without a book."""
    if not isinstance(book, dict):
        for n, r in enumerate(order, 1):
            r["nr"] = n
        return None
    held = {k: v for k, v in book.items() if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v > 0}
    used: set = set()
    fresh = []
    for r in order:
        n = held.get(_row_ident(r))
        if n is not None and n not in used:
            r["nr"] = n
            used.add(n)
        else:
            fresh.append(r)
    nxt = max([0, *held.values()]) + 1
    for r in fresh:
        r["nr"] = nxt
        held[_row_ident(r)] = nxt
        nxt += 1
    return held


def _by_number(out: dict, style: str, result: dict) -> None:
    """With a number book the numbers no longer run in the order of the rows: each bucket then lists its rows by their
    numbers (an asking tab first), as the cockpit's buckets order their points, so the print and the page agree"""
    if not isinstance(result.get("number_book"), dict) or style not in ("triage", "calm"):
        return
    big = 10 ** 9
    for b in out.get("buckets") or []:
        b["items"].sort(key=lambda r: (0 if r.get("tab_ref") else 1, r.get("nr") or big))


def _row_ident(row: dict) -> str:
    """A row the same in two builds of one result: its inbox item, task or ref, else its title and sources. An advice
    that stands for an inbox item past its section's `max:` is that item (round 2 of the cockpit simulation: the
    printed no. 4 "waits on you since ..." had no card of that number)"""
    if row.get("advise_inbox"):
        return f"inbox:{row['advise_inbox']}"
    if row.get("tab_ref"):
        return f"tab:{row['tab_ref']}"
    return _settled_key(row) or f"{row.get('title')}|{','.join(map(str, row.get('sources') or []))}|{row.get('url') or ''}"


def _printed_numbers(result: dict, profile: dict) -> tuple:
    """({row ident: (nr, bucket)}, the number book) of the briefing as it is printed from this result: the same items (a view reads every
    item of a section, past its `max:` too), the profile without the pass's
    max_items (its own, `_print_max`), what was settled in the cockpit left out as a printed run leaves it out"""
    printed = {k: v for k, v in result.items() if k != "numbering_settled"}
    printed.update(settled=result.get("numbering_settled"))
    view = dict(profile.get("view") if isinstance(profile.get("view"), dict) else {})
    # the numbers are the whole list's (build): a print as long as the list carries every one of them
    view["max_items"] = 10 ** 6
    # brevity and plan show a few rows or lay them into the day, and number every row in bucket order as triage does
    if style_of({**profile, "view": view}) in ("brevity", "plan"):
        view["style"] = "triage"
    plain = {k: v for k, v in profile.items() if k not in ("_whole", "_print_max")}
    built = build(printed, {**plain, "view": view})
    return ({_row_ident(r): (r["nr"], r.get("bucket")) for b in built.get("buckets") or [] for r in b["items"] if r.get("nr")},
            built.get("number_book"))


def _capped(shown: list, visible: list, cap: int) -> tuple:
    """(buckets, more, dropped): the rows of each shown bucket within `cap` for the whole view, but no bucket is
    starved: each keeps a few rows before the first takes the rest, or a long plan makes "waiting on others" vanish
    without a word"""
    mine = {b["id"]: [r for r in visible if r["bucket"] == b["id"]] for b in shown}
    room, left = {}, cap
    for b in shown:
        room[b["id"]] = min(BUCKET_FLOOR, len(mine[b["id"]]), left)
        left -= room[b["id"]]
    for b in shown:
        extra = min(left, len(mine[b["id"]]) - room[b["id"]])
        room[b["id"]] += extra
        left -= extra
    buckets, more, dropped = [], 0, 0
    for b in shown:
        take = mine[b["id"]][:room[b["id"]]]
        more += len(mine[b["id"]]) - len(take)
        if take:
            buckets.append({"id": b["id"], "title": b["title"], "items": take, "total": len(mine[b["id"]])})
        else:
            dropped += len(mine[b["id"]])
    return buckets, more, dropped


def numbered(view: dict) -> list:
    """The rows of a built view in the order the printed briefing numbers them, 1 first: every row of every bucket
    (triage), the rows listed first and per bucket (report), Today, Next days, Waiting on others and what the Bridge
    offers (calm); brevity and plan carry their numbers on the rows (build), sources none. The renderers print these numbers and
    the cockpit shows them on its cards, so "3 yes" means the same row in the chat and on the page"""
    style = view.get("style")
    if style == "report":
        return _report_listing(view)[0]
    if style == "calm":
        return [r for _bid, rows in _calm_parts(view) for r in rows]
    if style == "triage":
        return [r for b in view.get("buckets") or [] for r in b["items"]]
    return []


def asks_you(row: dict) -> bool:
    """Whether a row counts as waiting for you: every row that is no inbox item (a task, a board item), and of
    the inbox only the asks. An idea or a report due today still stands in Do, it just asks nothing of you. Read
    from the kind, so the cockpit (bridge_cockpit/model.py) counts its rows by the same rule."""
    return not row.get("inbox_id") or art_of_kind(row.get("inbox_kind")) == "ask"


def _headline(rows: list, events: list, now: dt.datetime, labels: dict, day_end: str) -> str:
    counts, day = _headline_parts(rows, events, now, labels, day_end)
    return " · ".join(counts + day)


def _headline_parts(rows: list, events: list, now: dt.datetime, labels: dict, day_end: str) -> tuple:
    """(the counts of Do, the day's parts): the cockpit says its own count of Do in front of the day's parts
    (headline_day), so one count never reads two ways on one page (round 4: "11 asks · 4 reports" beside 15)"""
    do = [r for r in rows if r["bucket"] == "do"]
    asks = sum(1 for r in do if asks_you(r))
    counts = [_count(labels, "yours_today", asks)]
    if len(do) > asks:
        # Do holds reports and ideas too: counted apart, so the number above a longer Do list explains itself (29.10.)
        counts.append(_count(labels, "do_reports", len(do) - asks))
    parts: list = []
    current = next((e for e in events if e[0] <= now < e[1]), None)
    upcoming = next((e for e in events if e[0] > now and e[0].date() == now.date()), None)
    if current:
        parts.append(labels["busy_until"].format(title=_short(current[2], 40),
                                                 time=_fmt_when(current[1].isoformat(timespec="minutes"),
                                                                now, labels).replace(f"{labels['today']} ", "")))
    elif upcoming:
        parts.append(labels["free_until"].format(time=f"{upcoming[0]:%H:%M}"))
    elif now.hour * 60 + now.minute < _hm(day_end):
        parts.append(labels["free_rest"])
    dated = [(_when(r["due"]), r["title"], r["due"]) for r in rows if r.get("due") and _when(r["due"])]
    dated += [(e[0], e[2], e[0].isoformat(timespec="minutes")) for e in events if e[0].date() > now.date()]
    dated = sorted((d for d in dated if d[0] > now), key=lambda d: d[0])
    if dated:
        _, title, raw = dated[0]
        parts.append(labels["next_date"].format(when=_fmt_when(raw, now, labels), title=_topic(title, 48)))
    return counts, parts


DAYLINE_CELLS = 40


def _dayline(events, now, day_start, day_end) -> str:
    """The workday as one line: · free, █ busy, ▲ now. Read at a glance, no legend needed."""
    start, end = _hm(day_start), _hm(day_end)
    span = end - start
    busy = _today(events, now)
    now_min = now.hour * 60 + now.minute
    cells = []
    for i in range(DAYLINE_CELLS):
        t = start + i * span / DAYLINE_CELLS
        cells.append("█" if any(s <= t < e for s, e, _ in busy) else "·")
    if start <= now_min < end:
        cells[int((now_min - start) / span * DAYLINE_CELLS)] = "▲"
    return f"{day_start} {''.join(cells)} {day_end}"


def _plan(rows, events, now, cfg, day_start, day_end) -> dict:
    """Lay your rows (do, then plan) into today's free gaps between start and end of day.

    Each row takes the earliest free gap long enough for it, so a long row that does not
    fit early never pushes a short one past a gap it would have fitted."""
    minutes = _int(cfg.get("default_minutes"), 30, 1)
    busy = sorted(_today(events, now))
    now_min = now.hour * 60 + now.minute
    first = max(_hm(day_start), -(-now_min // 15) * 15)
    stop = _hm(day_end)
    free, cursor = [], first
    for s, e, _ in busy:
        if s > cursor:
            free.append([cursor, min(s, stop)])
        cursor = max(cursor, e)
    if cursor < stop:
        free.append([cursor, stop])
    free = [f for f in free if f[1] > f[0]]
    slots = [{"start": _clock(s), "end": _clock(e), "title": t, "kind": "event"} for s, e, t in busy]
    later = []

    def named(r):
        # a row by its number, as the cockpit's card names it ("3 später" from the chat)
        return f"{r['nr']}. {r['title']}" if r.get("nr") else r["title"]

    for r in [r for r in rows if r["bucket"] == "do"] + [r for r in rows if r["bucket"] == "plan"]:
        length = r.get("estimate") or minutes
        gap = next((f for f in free if f[1] - f[0] >= length), None)
        if gap is None:
            later.append(named(r))
            continue
        slots.append({"start": _clock(gap[0]), "end": _clock(gap[0] + length), "title": r["title"],
                      "kind": "work", "why": r["why"], **({"nr": r["nr"]} if r.get("nr") else {})})
        gap[0] += length
    slots.sort(key=lambda s: (s["start"], s["kind"] != "event"))
    return {"slots": slots, "parallel": [named(r) for r in rows if r["bucket"] == "delegate"],
            "waiting": [named(r) for r in rows if r["bucket"] == "waiting"], "later": later, "shutdown": day_end}


# ---------------------------------------------------------------- draw

def _agenda_title(a: dict, labels: dict) -> str:
    """An agenda entry's title, an info event's tagged as such."""
    return f"{a['title']} [{labels['info_tag']}]" if a.get("info") else a["title"]


def draw(view: dict, color: bool = False, width: int | None = None) -> str:
    """Terminal text. Colour carries meaning only (due now, waiting, scaffolding dimmed)."""
    if view.get("style") == "report":
        return draw_report(view)
    if view.get("style") == "calm":
        return draw_calm(view)
    use = color and view.get("color", "auto") != "none"
    width = width or _int(view.get("width"), 100, 40)
    labels = view["labels"]
    titles = view.get("titles") or {b: DEFAULT_BUCKETS[b]["title"] for b in BUCKETS}

    def c(code, text):
        return f"\x1b[{code}m{text}\x1b[0m" if use else text

    def wrap(text, indent="", hang=None, style=None):
        lines = textwrap.wrap(text, width=width, initial_indent=indent, subsequent_indent=hang or indent,
                              break_long_words=False, break_on_hyphens=False) or [indent]
        return [c(style, line) if style else line for line in lines]

    out = []
    if view.get("headline"):
        out += wrap(view["headline"], style="1")
    if view.get("since"):
        out += wrap(view["since"], style="2")
    if view.get("dayline"):
        out.append(c("2", view["dayline"]) if use else view["dayline"])
    for line in view.get("clear") or []:
        out += wrap(f"✓ {line}", style="2")
    if view.get("agenda"):
        out.append("")
        out += wrap(f"── {labels['agenda_title']} ──", style="1")
        for a in view["agenda"]:
            clash = f"  ({labels['clashes'].format(title=a['clash'])})" if a.get("clash") else ""
            side = f"  ({labels['parallel'].format(title=a['parallel'])})" if a.get("parallel") else ""
            out += wrap(f"{a['when']}  {_agenda_title(a, labels)}{clash}{side}", indent="  ", hang="    ",
                        style="31" if clash else "2" if a.get("info") else None)

    if view["style"] == "brevity":
        for r in view.get("top", []):
            out.append("")
            out += wrap((f"{r['nr']}. " if r.get("nr") else "") + _marked(r) + r["title"], style="1")
            out += wrap(f"{labels['why']}: " + " · ".join(r["why"]), indent="  ", hang="  ", style="2")
    elif view["style"] == "plan" and view.get("plan"):
        plan = view["plan"]
        out.append("")
        for s in plan["slots"]:
            line = f"  {s['start']}-{s['end']}  " + (f"{s['nr']}. " if s.get("nr") else "") + s["title"]
            out += wrap(line, hang=" " * 15, style="2" if s["kind"] == "event" else None)
        for key, title, style in (("parallel", labels["meanwhile"], None), ("waiting", titles["waiting"], "2"),
                                  ("later", labels["later"], "2")):
            if plan.get(key):
                out += wrap(f"{title}: " + " · ".join(plan[key]), indent="  ", hang="    ", style=style)
        out += wrap(labels["shutdown"].format(time=plan["shutdown"]), indent="  ", style="1")
    else:
        n = 0
        for b in view["buckets"]:
            out.append("")
            head = f"── {b['title']} · {b.get('total', len(b['items']))} ──"
            out += wrap(head, style="1;31" if b["id"] == "do" else "2" if b["id"] == "waiting" else "1")
            for r in b["items"]:
                n += 1
                num = f"{r.get('nr') or n:>3}  "
                extras = list(r["why"])
                if len(r["sources"]) > 1:
                    extras.append("+".join(r["sources"]))
                if r["new"]:
                    extras.append(labels["new"])
                text = _marked(r) + r["title"] + (f"  ({' · '.join(extras)})" if extras else "")
                lines = textwrap.wrap(text, width=width, initial_indent=num, subsequent_indent=" " * len(num),
                                      break_long_words=False, break_on_hyphens=False)
                urgent = b["id"] == "do" and r["rank"] <= 1
                dim = b["id"] == "waiting" and not r.get("nudge")
                lines = [c("31", line) if urgent else c("2", line) if dim else line for line in lines]
                ref, url = r.get("ref"), str(r.get("url") or "")
                if use and ref and url.startswith(("https://", "http://")):
                    # OSC 8: the id itself is the link, in terminals that support it; others show the id.
                    link = f"\x1b]8;;{url}\x1b\\{ref}\x1b]8;;\x1b\\"
                    lines = [line.replace(ref, link, 1) if ref in line else line for line in lines]
                out += lines
        if n and view.get("answer_keys"):
            out.append("")
            out += wrap(_legend(view), style="2")
        if _aside_line(view):
            out.append("")
            out += wrap(_aside_line(view), style="2")

    if view.get("overview", "inline") != "file":
        out += _overview_lines(view, width, c, wrap)
    if view.get("workplace") and view["style"] != "brevity":
        out.append("")
        out += wrap(view["workplace"])
    # Housekeeping in every style: a failed source or a muted row is never silent.
    if view.get("show_hygiene", True) and view.get("hygiene"):
        out.append("")
        out += wrap(f"── {labels['housekeeping']} ──", style="2")
        for h in view["hygiene"]:
            out += wrap(h, indent="  · ", hang="    ", style="2")
    out.append("")
    if view.get("more"):
        out += wrap(labels["more"].format(n=view["more"]), style="2")
    out += wrap(labels["end"], style="2")
    return "\n".join(out)


ASIDE = ("later", "list", "done_today")


def _aside(counts) -> dict | None:
    """The out-of-sight counts a view carries: {later, list, done_today}, each a whole number; None uncounted"""
    if not isinstance(counts, dict):
        return None
    return {k: _int(counts.get(k), 0, 0) for k in ASIDE}


def aside_of_record(record, today: str) -> dict:
    """The out-of-sight counts of what was settled in the cockpit (briefing.py settled_record's shape): a row hidden
    until a later day is later, one on the watch list's day the watch list, a stream done for this time and a row
    marked done or not doing today done today; an inbox item counts in the inbox, a row filed to an item (Do it on
    an issue) not at all. The cockpit counts its own record by this one rule on every pass, so an answer kept there
    moves the counts at once (round 3 of the four answers: they lagged one step)"""
    out = {k: 0 for k in ASIDE}
    record = record if isinstance(record, dict) else {}
    done_on = record.get("hidden_done") or {}
    filed = set(record.get("hidden_filed") or ())
    for key, until in (record.get("hidden") or {}).items():
        if str(key).startswith("inbox:") or key in filed:
            continue
        if key in done_on:
            out["done_today"] += str(done_on[key])[:10] == today
            continue
        if answers.is_list_day(until):
            out["list"] += 1
        elif str(until) > today:
            out["later"] += 1
    out["done_today"] += sum(1 for key, day in (record.get("dismissed_on") or {}).items()
                             if not str(key).startswith("inbox:") and str(day)[:10] == today)
    return out


def _aside_line(view: dict) -> str | None:
    """"Out of sight: later 2 · watch list 5 · done today 1", the counts that are not zero; None for none"""
    counts, labels = view.get("aside") or {}, view["labels"]
    items = [labels[f"aside_{k}"].format(n=counts[k]) for k in ASIDE if counts.get(k)]
    return labels["aside"].format(items=" · ".join(items)) if items else None


def _legend(view: dict) -> str:
    """The one line that says the four answers every numbered row takes, in the view's language"""
    said = [a["say"] for a in (view.get("answers") or answers.defs(None))["answers"]]
    return view["labels"]["answer_legend"].format(words=" · ".join(said))


def _overview_lines(view: dict, width: int, c, wrap) -> list:
    """Boards and Activity: what moved, never what to do."""
    labels = view["labels"]
    out = []
    if view["style"] != "brevity" and view.get("boards"):
        out.append("")
        out += wrap(f"── {labels['boards_title']} ──", style="1")
        for b in view["boards"]:
            counts = b.get("counts") or {}
            parts = [f"{counts[st]} {labels['st_' + st]}" for st in BOARD_STATES if counts.get(st)]
            capped = f" {labels['capped'].format(n=b['capped'])}" if b.get("capped") else ""
            out += wrap(f"{board_name(b)}: " + (" · ".join(parts) or "0") + capped,
                        indent="  ", hang="    ")
    for act in (view.get("activity") or []) if view["style"] != "brevity" else []:
        out.append("")
        out += wrap(f"── {labels['activity_title'].format(days=act['days'])} ──", style="1")
        rows = act["rows"]
        spark_w = max(len(str(r.get("spark", ""))) for r in rows)
        tail_w = max(len(labels["commits"].format(n=r.get("total", 0))) for r in rows)
        name_w = min(24, max(len(str(r.get("id"))) for r in rows))
        branch_w = min(14, max(len(str(r.get("branch") or "")) for r in rows))
        room = width - (2 + 2 + spark_w + 2 + tail_w)
        if name_w + 2 + branch_w > room:          # narrow: the branch goes first, then the name shortens
            branch_w = 0
            name_w = max(8, min(name_w, room))
        for r in rows:
            branch = f"{str(r.get('branch') or '')[:branch_w]:<{branch_w}}  " if branch_w else ""
            out.append(f"  {str(r.get('id'))[:name_w]:<{name_w}}  {branch}"
                       f"{r.get('spark', '')}  {labels['commits'].format(n=r.get('total', 0))}")
    return out


def draw_overview(view: dict, color: bool = False, width: int | None = None) -> str:
    """Boards and Activity on their own, for `overview: file`."""
    use = color and view.get("color", "auto") != "none"
    width = width or _int(view.get("width"), 100, 40)

    def c(code, text):
        return f"\x1b[{code}m{text}\x1b[0m" if use else text

    def wrap(text, indent="", hang=None, style=None):
        lines = textwrap.wrap(text, width=width, initial_indent=indent, subsequent_indent=hang or indent,
                              break_long_words=False, break_on_hyphens=False) or [indent]
        return [c(style, line) if style else line for line in lines]
    return "\n".join(_overview_lines(view, width, c, wrap)).lstrip("\n") + "\n"


# ---------------------------------------------------------------- report (markdown)

def _cell(text) -> str:
    return " ".join(str(text if text is not None else "").split()).replace("|", "\\|")


def _table(head: list, rows: list) -> list:
    out = ["| " + " | ".join(_cell(h) for h in head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return out


def _why(r: dict, labels: dict) -> str:
    """The reason, not the plumbing: an id that names nothing a person can open goes,
    an issue or PR id becomes its link."""
    ref, url = r.get("ref"), str(r.get("url") or "")
    extras = []
    for w in r["why"]:
        if w and w == r.get("category"):     # one word naming the kind of row, not a fact about it (07.11.)
            continue
        if w and w == ref:
            if GLOBAL_ID.match(str(ref)):
                extras.append(f"[{ref}]({url})" if url.startswith(("https://", "http://")) else ref)
            continue
        extras.append(w)
    if r["new"]:
        extras.append(labels["new"])
    # one date per row: a due date says it, "back on" and "look again" beside it only contradict (07.11.)
    due_head = labels["due"].split("{")[0]
    if due_head and any(e.startswith(due_head) for e in extras):
        drop = tuple(h for h in (labels["back_on"].split("{")[0], labels["look_again"].split("{")[0]) if h)
        extras = [e for e in extras if not (drop and e.startswith(drop))]
    if r.get("bucket") == "do":       # the bucket already says it is yours
        extras = [e for e in extras if e != labels["only_you"]]
    return " · ".join(e for e in extras if e)


def _report_row(n: int, r: dict, labels: dict, bold: bool) -> list:
    """A numbered row: the title on its line, its facts on the next, so neither drowns the other (07.11.)."""
    title = _short(r["title"], TITLE_CHARS)
    head = f"{n}. {_marked(r)}" + (f"**{title}**" if bold else title)
    why = _why(r, labels)
    return [head + "  ", f"   {why}"] if why else [head]


def _mix(rows: list, k: int) -> list:
    """The first k rows taken in turn from each source, order kept within a source: a capped bucket shows a mix
    instead of k rows of whichever source came first. Your own rows go first, the board's inventory takes what
    is left: six sources on five lines would otherwise push your next steps off for a card from a backlog."""
    # A row that warns (a health section) or carries a date is never the one "+N more" hides: a deadline
    # behind board inventory was the morning's worst miss (07.11.).
    picked: list = [r for r in rows if r.get("health") or r.get("due")][:k]
    rest = [r for r in rows if not any(r is p for p in picked)]
    for tier in ([r for r in rest if r.get("rank", OWN_RANK) < OWN_RANK], [r for r in rest if r.get("rank", OWN_RANK) >= OWN_RANK]):
        queues: dict = {}
        for r in tier:
            queues.setdefault(r["sources"][0] if r.get("sources") else "", []).append(r)
        while len(picked) < k and any(queues.values()):
            for q in queues.values():
                if q and len(picked) < k:
                    picked.append(q.pop(0))
    order = {id(r): i for i, r in enumerate(rows)}
    return sorted(picked, key=lambda r: order[id(r)])


def _report_listing(view: dict) -> tuple:
    """(listed, shown_first, per) of a report: the rows in the order they are numbered (the first `top` of the view,
    then per bucket the `per_bucket` of the rest that _mix picks), the ids of the first ones, and per bucket
    (bucket, rest, picked)"""
    rcfg = view.get("report") or {}
    top, per_bucket = _int(rcfg.get("top"), 3, 1), _int(rcfg.get("per_bucket"), 5, 1)
    # the first rows are the buckets' own: new points named once (view.rest) are never what leads in bold
    rows = [r for b in view.get("buckets") or [] if b["id"] != "announce" for r in b["items"]]
    listed = rows[:top]
    shown_first = {id(r) for r in listed}
    per = []
    for b in view.get("buckets") or []:
        rest = [r for r in b["items"] if id(r) not in shown_first]
        if rest:
            pick = _mix(rest, per_bucket)
            per.append((b, rest, pick))
            listed = listed + pick
    return listed, shown_first, per


def draw_report(view: dict) -> str:
    """Markdown that reads like a report, by exception: one status line naming only
    what failed or needs a look, the first few things in bold, short lists per bucket
    with the rest counted, tables only where rows compare (calendar, boards, activity).
    The status line points at the numbers of the rows it warns about; a bucket counts
    only what it lists below First; "new" is said once on top when most rows are new."""
    labels = view["labels"]
    rcfg = view.get("report") or {}
    top, per_bucket = _int(rcfg.get("top"), 3, 1), _int(rcfg.get("per_bucket"), 5, 1)
    when = _when(view.get("collected_at"))
    out = [f"## {labels['report_title'].format(date=f'{when:%d.%m. %H:%M}' if when else '')}".rstrip(), ""]
    if view.get("headline"):
        out += [f"**{view['headline']}**", ""]

    # the body first: the status line names the numbers its rows got
    rows = [(b, r) for b in view.get("buckets") or [] for r in b["items"]]
    listed, shown_first, per = _report_listing(view)
    flood = len(listed) > 1 and sum(1 for r in listed if r["new"]) * 2 > len(listed)
    number = {id(r): n for n, r in enumerate(listed, 1)}

    body = []
    if rows:
        body += [f"### {labels['first_title']}", ""]
        for r in listed[:len(shown_first)]:
            body += _report_row(number[id(r)], {**r, "new": r["new"] and not flood}, labels, True)
        body.append("")
    for b, rest, pick in per:
        firsts = sum(1 for r in b["items"] if id(r) in shown_first)
        body += [f"### {b['title']} · {b.get('total', len(b['items'])) - firsts}", ""]
        for r in pick:
            body += _report_row(number[id(r)], {**r, "new": r["new"] and not flood}, labels, False)
        hidden = len(rest) - len(pick) + (b.get("total", len(b["items"])) - len(b["items"]))
        if hidden > 0:
            body.append(f"\n*{labels['bucket_more'].format(n=hidden)}*")
        body.append("")
    if view.get("dropped"):       # a whole bucket that did not fit is said, never just missing
        body += [f"*{labels['bucket_more'].format(n=view['dropped'])}*", ""]
    if view.get("off_day"):
        body += [f"*{labels['off_day'].format(n=view['off_day'])}*", ""]
    if view.get("collapsed"):
        body += [f"*{labels['collapsed'].format(items=' · '.join(view['collapsed']))}*", ""]
    if _aside_line(view):
        body += [f"*{_aside_line(view)}*", ""]
    if listed and view.get("answer_keys"):
        body += [f"*{_legend(view)}*", ""]

    failed = [st for st in view.get("status") or [] if st.get("status") == "error"]
    warn = [st for st in view.get("status") or [] if st.get("health") and not st.get("status") and st["count"]]
    clear = [st["title"] for st in view.get("status") or [] if st.get("health") and not st.get("status")
             and not st["count"]]
    parts = [f"✗ {st['title']} ({_short(st.get('reason', ''), 50)})" for st in failed]
    for st in warn:
        nums = [str(number[id(r)]) for r in listed if st.get("sid") in (r.get("sources") or [])]
        count = labels["status_rows"].format(n=st["count"], rows=", ".join(nums)) if nums else st["count"]
        parts.append(f"⚠ {st['title']} ({count})")
    if clear:
        parts.append("✓ " + ", ".join(clear))
    if parts:
        out += [f"**{labels['lage']}:** " + " · ".join(parts), ""]
    if flood and view.get("since"):
        out += [f"*{view['since']}*", ""]

    agenda = view.get("agenda") or []
    if len(agenda) == 1:
        a = agenda[0]
        out += [f"**{labels['agenda_title']}:** {a['when']} {_agenda_title(a, labels)}", ""]
    elif agenda:
        out += _table([labels["col_when"], labels["col_what"], labels["col_note"]],
                      # the do row explains a clash; the table only marks it. A parallel
                      # info event has no do row, so the note names it.
                      [[a["when"], _agenda_title(a, labels),
                        " · ".join(([("⚠")] if a.get("clash") else []) +
                                   ([labels["parallel"].format(title=a["parallel"])] if a.get("parallel") else []))]
                       for a in agenda]) + [""]
    out += body

    if view.get("overview", "inline") != "file":
        if view.get("boards"):
            out += [f"### {labels['boards_title']}", ""]
            out += _table([labels["col_board"]] + [labels["st_" + st] for st in BOARD_STATES],
                          [[board_name(b) + (f" {labels['capped'].format(n=b['capped'])}"
                                                                    if b.get("capped") else "")]
                           + [str((b.get("counts") or {}).get(st) or "") for st in BOARD_STATES]
                           for b in view["boards"]]) + [""]
        for act in view.get("activity") or []:
            out += [f"### {labels['activity_title'].format(days=act['days'])}", ""]
            out += _table([labels["col_repo"], labels["col_branch"], labels["col_days"].format(days=act["days"]),
                           labels["col_commits"]],
                          [[r.get("id"), r.get("branch") or "", r.get("spark", ""), str(r.get("total", 0))]
                           for r in act["rows"]]) + [""]
    if view.get("workplace"):
        out += [view["workplace"], ""]
    if view.get("show_hygiene", True) and view.get("hygiene"):
        out += [f"*{labels['housekeeping']}:* " + " · ".join(view["hygiene"]), ""]
    out.append(f"*{labels['end']}*")
    return "\n".join(out)


# ---------------------------------------------------------------- calm (markdown, almost no typography)

def _calm_link(r: dict) -> str | None:
    """Where a row's title leads: its issue or PR, else its task's STATUS.md (a path the terminal opens)."""
    url = str(r.get("url") or "")
    if url.startswith(("https://", "http://")):
        return url
    if r.get("task"):
        return f"work/tasks/{r['task']}/STATUS.md"
    return url if url.endswith("STATUS.md") else None


def _calm_title(r: dict, labels: dict, limit: int = 80, step: bool = True) -> str:
    # a task row says its next step (what to do), its own title only names the task; the link opens the task
    pure_task = step and (r.get("sources") or [None])[0] == "tasks" and not r.get("inbox_id")
    title = str(r.get("step") if pure_task and r.get("step") else r.get("title") or "")
    head = labels["waiting_for"].split("{")[0]
    if head and title.startswith(head):
        title = title[len(head):]
    text = _short(title, limit).replace("[", "(").replace("]", ")")
    link = _calm_link(r)
    return f"{_marked(r)}[{text}]({link})" if link else f"{_marked(r)}{text}"


def _calm_parts(view: dict) -> list:
    """The rows calm shows, bucket by bucket in the view's order (the cockpit's order, so the numbers match):
    Today (do), Next days (plan: `per_bucket` of them, dated ones taken first, shown in the bucket's order), up to
    three the Bridge offers (delegate), Waiting on others. [(bucket id, rows)]"""
    per = _int((view.get("report") or {}).get("per_bucket"), 5, 1)
    out = []
    for b in view.get("buckets") or []:
        rows = list(b.get("items") or [])
        if b["id"] == "plan":
            dated = sorted([r for r in rows if r.get("due")], key=lambda r: str(_when(r["due"])))
            keep = {id(r) for r in (dated + [r for r in rows if not r.get("due")])[:per]}
            rows = [r for r in rows if id(r) in keep]
        elif b["id"] == "delegate":
            rows = rows[:3]
        out.append((b["id"], rows))
    return out


def _github_lines(view: dict) -> list:
    """view.github as a few lines: the count by status, what is on no board and your pull requests, the boards with
    the most, and where to start, with its link and reason"""
    g = view.get("github")
    if not isinstance(g, dict) or not (g.get("assigned") or g.get("own_prs") or g.get("review_requested")):
        return []
    labels = view["labels"]
    order = ("review", "in_progress", "blocked", "ready", "new")
    states = " · ".join(f"{g['states'][st]} {labels['st_' + st]}" for st in order if (g.get("states") or {}).get(st))
    out = ["", f"**{labels['github_title']}**",
           labels["github_assigned"].format(n=g["assigned"], states=states or "0"),
           labels["github_more"].format(unboarded=g["unboarded"], prs=g["own_prs"], requested=g["review_requested"])]
    if g.get("boards"):
        out.append(labels["github_boards"].format(items=", ".join(f"{b['name']} {b['n']}" for b in g["boards"][:3])))
    st = g.get("start")
    if st:
        text = _short(st["title"], 80).replace("[", "(").replace("]", ")")
        title = f"[{text}]({st['url']})" if str(st.get("url") or "").startswith("http") else text
        reason = labels[f"github_why_{st['reason']}"].format(days=st.get("days") or 0)
        out.append(labels["github_start"].format(title=title, reason=reason))
    return out


def draw_calm(view: dict) -> str:
    """The same rows as the report, said quietly: a date line, Today, Next days with the date in front,
    Waiting on others in one line of names, what the Bridge offers, one count of the rest. Bold only for
    the headings; no italics, no brackets of facts, no answer letters (07.11.2026)."""
    labels = view["labels"]
    rcfg = view.get("report") or {}
    per = _int(rcfg.get("per_bucket"), 5, 1)
    now = _when(view.get("collected_at")) or dt.datetime.now()
    days = [d.strip() for d in labels["weekdays"].split(",")]
    months = [m.strip() for m in labels["months"].split(",")]
    title = labels["calm_title"].format(weekday=days[now.weekday()] if len(days) == 7 else "",
                                        day=now.day, month=months[now.month - 1] if len(months) == 12 else now.month)
    by = {b["id"]: b for b in view.get("buckets") or []}
    total = sum(b.get("total", len(b["items"])) for b in by.values())
    parts = _calm_parts(view)
    today = next((rows for bid, rows in parts if bid == "do"), [])
    waiting_n = (by.get("waiting") or {}).get("total", len(next((rows for bid, rows in parts if bid == "waiting"), [])))
    if isinstance(view.get("waiting_n"), int):
        waiting_n = view["waiting_n"]

    out = [f"**{title.strip(', ')}**",
           ((labels["calm_off"] + " ") if view.get("off_today") else "")
           + labels["calm_summary"].format(n=(by.get("do") or {}).get("total", len(today)), w=waiting_n)]
    failed = [st for st in view.get("status") or [] if st.get("status") == "error"]
    if failed:
        out.append(labels["calm_failed"].format(items=", ".join(st["title"] for st in failed)))
    n = 0
    first = None
    # the four buckets' own titles, as every other style and the cockpit say them (round 2 of the four answers: calm said
    # Today, Next days and "I'll do it if you want"); the calm words only where a view names no title
    heads = {"do": labels["calm_today"], "plan": labels["calm_next"], "delegate": labels["calm_delegate"],
             "waiting": labels["calm_waiting"], "announce": labels["announce_title"]}
    heads.update({b["id"]: b["title"] for b in (view.get("bucket_defs") or view.get("buckets") or [])
                  if isinstance(b, dict) and b.get("id") in heads and b.get("title")})
    for bid, rows in parts:
        if not rows:
            continue
        out += ["", f"**{heads[bid]}**"]
        for r in rows:
            n += 1
            first = first or r.get("nr") or n
            if bid == "waiting":
                # each row numbered like the others (21.11.2026), so "4 do" names it as the cockpit's card does; on a
                # line of its own each row names its topic too: "Ada until 31.12" twice said nothing apart
                who = str(r.get("who") or "").strip()
                topic = _calm_title({**r, "url": None, "task": None, "mark": None}, labels, step=False)
                name = f"{who} ({_topic(topic, 40)})" if who else _topic(topic, 50)
                if r.get("until"):
                    name += " " + labels["calm_until_short"].format(date=_fmt_when(r["until"], now, labels))
                out.append(f"{r.get('nr') or n}. {name}")
                continue
            when = ""
            if bid == "plan" and r.get("due"):
                when = labels["calm_until"].format(date=_fmt_when(r["due"], now, labels))
            out.append(f"{r.get('nr') or n}. {when}{_calm_title(r, labels)}")
    shown = sum(len(rows) for _bid, rows in parts)
    out += _github_lines(view)
    hint = None
    if view.get("collections"):
        say = (view.get("answers") or {}).get("words") or {}
        out += ["", f"**{labels['coll_title']}**"]
        for c in view["collections"]:
            word = say.get(f"say_{c.get('propose')}", "") if c.get("propose") else ""
            line = labels["coll_line"].format(letter=c["letter"], title=c["title"], n=c["n"],
                                              numbers=number_ranges(c["numbers"]), propose=word)
            out.append(line if word else line.rsplit(",", 1)[0])
        first_c = view["collections"][0]
        hint = labels["coll_answer"].format(letter=first_c["letter"], nr=(first_c["numbers"] or [1])[0],
                                            propose=say.get(f"say_{first_c.get('propose') or 'obsolete'}", "obsolete"))
    rest = max(0, total - shown) + (view.get("off_day") or 0) + (view.get("collapsed_n") or 0)
    tail = []
    if rest:
        tail.append(labels["calm_rest_off" if view.get("off_today") else "calm_rest"].format(n=rest))
    if first:
        tail.append(labels["calm_answer"].format(n=first))
    if hint:
        tail.append(hint)
    if _aside_line(view):
        tail.append(_aside_line(view))
    # view.rest: calm says no housekeeping, but what rests and what could go are one line each
    tail += [t["text"] for t in view.get("tend") or () if t.get("kind") in ("rest_begins", "asleep", "tidy")]
    if tail:
        out += [""] + tail
    return "\n".join(out)


# ---------------------------------------------------------------- dashboard pages

def _page_when(value, now: dt.datetime, labels: dict) -> str:
    """Today as its time alone, an earlier day as its date, a later one as `_fmt_when`
    says it; nothing for no date."""
    when = _when(value)
    if when is None:
        return ""
    if when.date() == now.date():
        return f"{when:%H:%M}" if _has_time(value) else labels["today"]
    if when.date() < now.date():   # the hour of an earlier change is noise
        return f"{when:%d.%m}"
    return _fmt_when(value, now, labels)


def _text(value) -> str:
    if isinstance(value, list):
        return ", ".join(str(v) for v in value if v not in (None, ""))
    return "" if value in (None, "") else str(value)


def _today_count(item: dict) -> int:
    counts = item.get("counts")
    return counts[-1] if isinstance(counts, list) and counts and isinstance(counts[-1], int) else 0


SECRET_QUERY = re.compile(r"(?:^|&)(?:code|token|access_token|sig|signature|key|apikey|api_key|password|secret)=",
                          re.I)


def _safe_link(link, root: Path | None) -> str | None:
    """A link a dashboard may show and hand to the agent: a web address without
    credentials (none at all when its query carries a key), or a file inside the Bridge."""
    if not isinstance(link, str) or not link:
        return None
    if link.startswith(("http://", "https://")):
        parts = urllib.parse.urlsplit(link)
        if SECRET_QUERY.search(parts.query):
            return None
        host = parts.hostname or ""
        netloc = host + (f":{parts.port}" if parts.port else "")
        return urllib.parse.urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    if root is None:
        return None
    base = root.resolve()
    path = (Path(link) if Path(link).is_absolute() else base / link).resolve()
    if path != base and base not in path.parents:   # never a file outside the Bridge
        return None
    return path.as_uri() if path.exists() else None


def meter_of(value) -> dict | None:
    """A row's optional gauge, as a source hands it: `value` (a number from 0), `max` (above 0; without
    it a dashboard scales the rows of a section against each other), `unit` (up to 8 characters) and
    `elapsed` (0 to 1: how much of the time window behind the value has passed), `window_h` (how long
    that window is, in hours, up to a year: with it a dashboard reckons the share per day), and against a max
    `warn` and `bad`, where those ranges begin. A dashboard draws it as
    a bar; a field it cannot trust becomes None, a value it cannot read drops the whole gauge."""
    if not isinstance(value, dict):
        return None
    def num(x):
        return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf") else None
    v = num(value.get("value"))
    if v is None or v < 0:
        return None
    top, elapsed, unit = num(value.get("max")), num(value.get("elapsed")), value.get("unit")
    window = num(value.get("window_h"))
    top = top if top is not None and top > 0 else None
    # where warning and bad begin, in the value's unit: only against a max, inside it, warn before bad
    warn, bad = (num(value.get(k)) for k in ("warn", "bad"))
    warn, bad = (x if top is not None and x is not None and 0 <= x <= top else None for x in (warn, bad))
    if warn is not None and bad is not None and bad <= warn:
        warn = bad = None
    return {"value": v, "max": top,
            "unit": unit if isinstance(unit, str) and 0 < len(unit) <= 8 else None,
            "elapsed": elapsed if elapsed is not None and 0 <= elapsed <= 1 else None,
            "warn": warn, "bad": bad, "window_h": window if window is not None and 0 < window <= 24 * 366 else None}


def _page_row(kind: str, item: dict, entry: dict, now: dt.datetime, labels: dict, root: Path | None = None,
              marks: list = (), you=WHO_YOU) -> dict:
    """One row as every page draws it: when, title, detail, tone, url; plus what it leads to:
    the task (its tab) and whether it is worth asking about (a finding, an issue)."""
    iid = _text(item.get("id"))
    title = (_text(item.get("title")) or iid).replace("**", "")   # a log line's bold is markup, not text
    if kind == "tracker" and GLOBAL_ID.match(iid) and not title.startswith(iid):
        title = f"{iid} {title}"
    state = _text(item.get("raw_state")) or _text(item.get("state"))

    if "when" in entry:
        when = _page_when(item.get(entry["when"]), now, labels)
    elif kind == "commits":
        when = labels["commits_today"].format(n=_today_count(item))
    elif kind == "calendar":
        when = _page_when(item.get("start"), now, labels)
    elif kind == "command":
        when = _page_when(item.get("due"), now, labels)   # a probe stamps every row with the run time
    else:
        when = _page_when(item.get("due") or item.get("changed_at"), now, labels)

    if "detail" in entry:
        fields = [entry["detail"]] if isinstance(entry["detail"], str) else entry["detail"]
        parts = [_text(item.get(f)) for f in fields]
    elif kind == "calendar":
        end = _when(item.get("end"))
        start = _when(item.get("start"))
        parts = [labels["until"].format(time=f"{end:%H:%M}") if end and start and end.date() == start.date() else "",
                 _text(item.get("calendar")), labels["info_tag"] if item.get("info") is True else ""]
    elif kind == "tracker":
        project = _text(item.get("project"))
        linked = item.get("linked_task") if isinstance(item.get("linked_task"), dict) else {}
        prs = [p for p in item.get("prs") or [] if isinstance(p, dict) and _text(p.get("id"))]
        parts = ["PR" if item.get("type") == "pr" else "", state,
                 "" if project and iid.startswith(project) or entry.get("view") == "board" else project,
                 _text(item.get("priority")), _text(item.get("note")),
                 " ".join(f"PR #{_text(p['id']).rsplit('#', 1)[-1]}" + (f" ({labels['gh_draft']})" if p.get("draft") else "")
                          for p in prs),
                 labels["gh_task"].format(slug=_text(linked.get("slug"))) if _text(linked.get("slug")) else ""]
    elif kind == "commits":
        parts = [f"{_text(item.get('spark'))} {_text(item.get('branch'))}".strip()]
    elif kind in ("activity", "workplace"):
        parts = [_text(item.get("project"))]
    elif kind == "inbox" and _text(item.get("waiting_on")):
        # runs on: what it waits on and the day to look again say more than kind and gate
        parts = [_short(_text(item["waiting_on"]), 40), labels["look_again"].format(
            when=_fmt_when(item.get("until"), now, labels)) if _text(item.get("until")) else ""]
    elif kind == "inbox":
        parts = [_text(item.get("kind")), _text(item.get("gate"))]
    elif kind == "tasks":
        parts = [_text(item.get("priority")), _text(item.get("project")), _short(_text(item.get("blocked_by")), 40)]
    else:
        parts = [state, _text(item.get("project"))]
    detail = " · ".join(p for p in parts if p)

    url = _safe_link(item.get(entry.get("link", "url")), root)
    # The task a row belongs to: a dashboard jumps to its tab, or opens one.
    task = item.get("task") if isinstance(item.get("task"), str) else iid if kind in ("workplace", "tasks") else None

    stamp = _when(item.get("start") if kind == "calendar" else item.get("changed_at"))
    own = item.get("tone")
    if entry.get("alarm") is True:
        tone = "bad"
    elif own in ("bad", "warn", "dim", "none"):   # the source knows best what its row means
        tone = None if own == "none" else own
    elif item.get("state") == "blocked":
        tone = "bad"
    elif kind == "inbox" and item.get("urgency") == "now" or kind == "tasks" and item.get("blocked_by"):
        tone = "warn"
    elif kind == "command":
        tone = "warn"
    elif kind == "calendar" and stamp is not None and stamp < now:
        tone = "dim"
    elif kind == "activity" and stamp is not None and stamp.date() != now.date():
        tone = "dim"
    elif kind == "commits" and _today_count(item) == 0:
        tone = "dim"
    else:
        tone = None
    row = {"title": title, "when": when, "detail": detail, "tone": tone, "url": url, "task": task or None,
           "ask": tone in ("bad", "warn") or kind in ("tracker", "inbox"), "mark": mark_for(list(marks), title, item)}
    if kind == "tasks":
        row.update(priority=_text(item.get("priority")) or None, state=_text(item.get("state")) or None,
                   lines=_task_lines(item), board=task_board(item, you))
    elif kind == "calendar":
        # where and with whom, in full when the event is opened (a tag would cut a list of people)
        people = ", ".join(_text(p) for p in item.get("attendees") or [] if _text(p))
        lines = [{"kind": k, "text": v} for k, v in (("where", _text(item.get("location"))), ("people", people)) if v]
        if lines:
            row["lines"] = lines
    elif kind == "inbox" and _text(item.get("waiting_on")):
        row.update(lines=[{"kind": "blocked", "text": _text(item["waiting_on"])},
                                        {"kind": "look", "text": _text(item.get("until"))}])
    meter = meter_of(item.get("meter"))
    if meter:
        row["meter"] = meter
    if kind in ("calendar", "activity") and stamp is not None:     # when it begins (a countdown), when it was written
        row["at"] = stamp.isoformat(timespec="minutes")
    if kind == "calendar":
        row["cal"] = calendar_facts(item, now)       # one field each, for the agenda view
    elif kind == "command":
        # the date of the first column as a date, so a dates page can count what is due or overdue
        due = _when(item.get(entry["when"]) if "when" in entry else item.get("due"))
        if due is not None:
            row["due_at"] = due.date().isoformat()
    # optional hints for a drawn section: which group a row belongs to, which symbol it wears
    for key, cap in (("group", 80), ("icon", 24)):
        if isinstance(item.get(key), str) and item[key].strip():
            row[key] = item[key].strip()[:cap]
    # a log row belongs to its context (task or repository): `view: groups` lists the rows under it
    if kind == "activity" and "group" not in row and _text(item.get("project")):
        row["group"] = _text(item.get("project"))[:80]
    # and wears the glyph of its activity type (`view: log` draws it beside the time)
    if kind == "activity" and _text(item.get("state")).strip():
        row["glyph"] = _text(item["state"]).strip()[:8]
    if kind == "inbox" and iid:      # the item's id: a dashboard joins its triage and its close by it
        row["inbox"] = iid[:160]
    elif kind == "tracker" and not task and _text(item.get("inbox")):
        row["inbox"] = _text(item["inbox"])[:160]      # an agent was started on the row: its inbox item stands for it
    # whether a person can hand this row on (Do it, Advise, Later, Settle): a finding or a tracker row by
    # default, whatever the page entry says otherwise; a row with an inbox item or a task has its own path
    row["actionable"] = not (row.get("inbox") or row["task"]) and (
        entry["actionable"] if isinstance(entry.get("actionable"), bool) else tone in ("bad", "warn") or kind == "tracker")
    if iid:      # the source's own id: the cockpit keys the row by it, the inbox item it files too
        row["id"] = iid[:200]
    # a command row's own steps (docs/briefings.md, actions_argv); the row id says which row they act on
    steps = [{"id": a["id"], "label": a["label"].strip()[:40], **({"text": True} if a.get("text") is True and kind == "command" else {}),
              **({"does": _text(a["does"]).strip()[:240]} if kind == "command" and isinstance(a.get("does"), str) and a["does"].strip() else {})}
             for a in item.get("actions") or []
             if isinstance(item.get("actions"), list) and isinstance(a, dict) and isinstance(a.get("id"), str)
             and ACTION_ID_RE.match(a["id"]) and isinstance(a.get("label"), str) and a["label"].strip()][:8]
    if kind in ("command", "calendar", "tracker") and steps and isinstance(item.get("id"), str):
        row["actions"], row["row_id"] = steps, item["id"][:200]
        if kind == "command":
            row["check"] = check_of(item, steps)
    if kind == "tracker" and isinstance(item.get("id"), str) and (
            re.match(r"^[\w.-]+/[\w.-]+#\d+\Z", item["id"]) or item.get("type") == "draft"):
        row["row_id"] = item["id"]           # a GitHub row: the dashboard asks for its detail by it (not a draft's)
        row["flags"] = github_flags(item, now)
        if _text(item.get("assignee")):
            row["who"] = _text(item["assignee"])[:60]     # the person filter
        row["gh"] = github_facts(item, now)
    # an event's calendar: a fact when it is opened, a filter on the dates page
    tags = tags_of({labels["tag_calendar"]: _text(item["calendar"])}) if kind == "calendar" and _text(item.get("calendar")) \
        else tags_of(item.get("tags"))
    if tags:
        row["tags"] = tags
    account = item.get("account")
    if isinstance(account, dict) and isinstance(account.get("id"), str) and ACCOUNT_ID_RE.match(account["id"]):
        row["account"] = {"id": account["id"]}
        if isinstance(account.get("status"), str) and 0 < len(account["status"]) <= 24:
            row["account"]["status"] = account["status"]
    return row


ACTION_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,39}\Z")      # the same rule as briefing.py ACTION_RE
# the record a row opens: a task or stream, an inbox item, or one file of a task's or stream's folder
RECORD_RE = re.compile(r"^(?:task:[A-Za-z0-9][\w.-]*|inbox:[A-Za-z0-9][\w.-]*|file:[A-Za-z0-9][\w.-]*/[^\x00-\x1f]+)\Z")
CHECK_FACTS = 8


def check_of(item: dict, steps: list) -> dict | None:
    """What `view: checkoff` draws beside a command row's steps: `suggest` (the step picked beforehand, one the
    row offers), `record` (where its title leads) and `facts` [{label, text}] shown when it is opened."""
    suggest = item.get("suggest") if any(s["id"] == item.get("suggest") for s in steps) else None
    record = item.get("record")
    record = record if isinstance(record, str) and len(record) <= 300 and RECORD_RE.match(record) else None
    facts = [{"label": _text(f["label"])[:40], "text": _text(f["text"])[:600]}
             for f in (item.get("facts") if isinstance(item.get("facts"), list) else [])
             if isinstance(f, dict) and _text(f.get("label")) and _text(f.get("text"))][:CHECK_FACTS]
    return {"suggest": suggest, "record": record, "facts": facts} if suggest or record or facts else None

BOARD_STATES = ("new", "ready", "in_progress", "review", "blocked")
BOARD_MODES = ("off", "mine", "all")
QUIET_DAYS = 14
PR_AGE_RE = re.compile(r"(\d+) day")


def board_name(b: dict) -> str:
    """A board as the text briefing names it: `#<number> <name>`, a repository of repo_issues by its name alone."""
    return f"#{b['number']} {b.get('name')}" if b.get("number") is not None else str(b.get("name"))


def boards_of(summary: list) -> list:
    """The board summary as a dashboard draws it: name, slug, open cards per state, the switch."""
    out = []
    for b in summary[:40]:
        if not isinstance(b, dict) or not _text(b.get("name")):
            continue
        counts = b.get("counts") if isinstance(b.get("counts"), dict) else {}
        out.append({"name": _text(b["name"])[:80], "slug": _text(b.get("slug"))[:64] or None,
                    "number": b.get("number") if isinstance(b.get("number"), int) else None,
                    "org": _text(b.get("org"))[:80] or None,
                    "open": b.get("open") if isinstance(b.get("open"), int) else None,
                    "counts": {k: int(counts[k]) for k in BOARD_STATES if isinstance(counts.get(k), int)},
                    "capped": b.get("capped") if isinstance(b.get("capped"), int) else None,
                    **({"mode": b["mode"]} if b.get("mode") in BOARD_MODES else {}),
                    # a repository of `repo_issues`: switched like a board, its issues under its name
                    **({"kind": "repo"} if b.get("kind") == "repo" else {}),
                    **({"mine_only": True} if b.get("mine_only") is True else {})})
    return out


def github_flags(item: dict, now: dt.datetime) -> list:
    """What a GitHub row is, as the words a dashboard's figures filter by."""
    flags = []
    if item.get("assigned_to_me"):
        flags.append("mine")
    if item.get("category") == "qa" and item.get("type") == "pr":
        flags.append("ask_review")
    # your own pull request: the search says so in raw_state, or in note once a board card took the row over
    if item.get("type") == "pr" and (_text(item.get("note")) or _text(item.get("raw_state"))).startswith("your PR"):
        flags.append("my_pr")
    if item.get("state") in ("in_progress", "review", "blocked"):
        flags.append(item["state"])
    if item.get("untasked") is True:          # assigned to you, and no task or stream names it
        flags.append("untasked")
    changed = _when(item.get("changed_at"))
    if changed is not None and (now - changed).days >= QUIET_DAYS:      # _when gives local, naive times
        flags.append("quiet")
    return flags


GH_ID_RE = re.compile(r"^([\w.-]+/[\w.-]+)#(\d+)\Z")


CAL_DAY_START = 8          # the working day a free block is looked for in, and a dashboard's timeline spans
CAL_DAY_END = 20


def calendar_facts(item: dict, now: dt.datetime) -> dict:
    """An event's facts as a dashboard draws them, one field each: start and end (local, to the minute),
    its day, how long it takes, whether it fills the day, its calendar, whether it is information only
    (`info_calendars`), where it is and whether it is online (a meeting link), the people, and whether it is
    over or running now. `overlaps` (the titles it collides with) is added by the section."""
    start = _when(item.get("start"))
    end = _when(item.get("end")) or start
    all_day = bool(start and (len(_text(item.get("start"))) <= 10 or (end and (end - start) >= dt.timedelta(hours=23))))
    minutes = int((end - start).total_seconds() // 60) if start and end and end > start else 0
    people = [_text(x)[:80] for x in item.get("attendees") or [] if _text(x)][:20]
    return {"start": start.isoformat(timespec="minutes") if start else None,
            "end": end.isoformat(timespec="minutes") if end else None,
            "day": start.date().isoformat() if start else None, "minutes": minutes, "all_day": all_day,
            "calendar": _text(item.get("calendar"))[:60] or None, "info": item.get("info") is True,
            "where": _text(item.get("location"))[:160] or None, "online": bool(_text(item.get("url"))),
            "people": people, "past": bool(end and end <= now),
            "running": bool(start and end and start <= now < end and not all_day), "overlaps": []}


def _intervals(cals: list) -> list:
    """The busy time of the events that count (not information, not all day), as (start, end) pairs."""
    out = []
    for c in cals:
        if c.get("info") or c.get("all_day") or not c.get("start") or not c.get("end"):
            continue
        a, b = dt.datetime.fromisoformat(c["start"]), dt.datetime.fromisoformat(c["end"])
        if b > a:
            out.append((a, b))
    return sorted(out)


def _merged(spans: list) -> list:
    out: list = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def mark_overlaps(rows: list) -> None:
    """Each event that collides with another that counts names the other (up to three titles)."""
    timed = [(r, dt.datetime.fromisoformat(r["cal"]["start"]), dt.datetime.fromisoformat(r["cal"]["end"]))
             for r in rows if isinstance(r.get("cal"), dict) and r["cal"].get("start") and r["cal"].get("end")
             and not r["cal"].get("info") and not r["cal"].get("all_day")]
    for i, (r, a, b) in enumerate(timed):
        for j, (o, c, d) in enumerate(timed):
            if i != j and a < d and c < b and len(r["cal"]["overlaps"]) < 3:
                r["cal"]["overlaps"].append(o["title"][:80])


def calendar_figures(cals: list, now: dt.datetime) -> dict:
    """The figures above an agenda: today, tomorrow and the next seven days (events that count), today's busy
    minutes, how many events collide, the next event, and the longest free block left today between
    CAL_DAY_START and CAL_DAY_END. Information calendars are counted apart (`info_week`)."""
    today = now.date()
    mine = [c for c in cals if not c.get("info") and c.get("day")]

    def on(c, d):
        return c["day"] == d.isoformat()
    week = [c for c in mine if today <= dt.date.fromisoformat(c["day"]) < today + dt.timedelta(days=7)]
    busy_today = sum(int((b - a).total_seconds() // 60)
                     for a, b in _merged([x for x in _intervals([c for c in mine if on(c, today)])]))
    upcoming = sorted((c for c in mine if c.get("start") and not c.get("all_day")
                       and dt.datetime.fromisoformat(c["start"]) > now), key=lambda c: c["start"])
    first = upcoming[0] if upcoming else None
    day_end = dt.datetime.combine(today, dt.time(CAL_DAY_END))
    cursor = max(now.replace(second=0, microsecond=0), dt.datetime.combine(today, dt.time(CAL_DAY_START)))
    free, free_at = 0, None
    for a, b in _merged(_intervals([c for c in mine if on(c, today)])) + [(day_end, day_end)]:
        if b <= cursor:
            continue
        gap = int((min(a, day_end) - cursor).total_seconds() // 60)
        if gap > free:
            free, free_at = gap, cursor.isoformat(timespec="minutes")
        cursor = max(cursor, b)
        if cursor >= day_end:
            break
    return {"today": sum(1 for c in mine if on(c, today)), "busy_today": busy_today,
            "tomorrow": sum(1 for c in mine if on(c, today + dt.timedelta(days=1))), "week": len(week),
            "overlaps": sum(1 for c in mine if c.get("overlaps")),
            "next": {"start": first["start"], "title": first.get("title") or ""} if first else None,
            "free_today": {"minutes": free, "from": free_at} if free_at else None,
            "info_week": sum(1 for c in cals if c.get("info") and c.get("day")
                             and today <= dt.date.fromisoformat(c["day"]) < today + dt.timedelta(days=7)),
            "day_start": CAL_DAY_START, "day_end": CAL_DAY_END}


def github_facts(item: dict, now: dt.datetime) -> dict:
    """A GitHub row's facts as a dashboard draws them, one field each instead of a detail line: the plain
    title, repository and number, the normalized state and the board's own word for it, the board's priority
    (board.priority_field), labels, people, the pull requests that close it, the task that syncs it (or that none
    does), when it last changed and how long it has been quiet. Round 6c, for the page's filters and its rows: the
    board it stands on and the others that hold it too, who opened it (and whether you did), every assignee and
    label (the page shows a few and counts the rest), and a pull request's draft flag, review and checks."""
    m = GH_ID_RE.match(_text(item.get("id")))
    people = [p for p in (item.get("assignees") or [item.get("assignee")]) if isinstance(p, str) and p][:10]
    board = item.get("board") if isinstance(item.get("board"), dict) else {}
    pr = item.get("pr_status") if isinstance(item.get("pr_status"), dict) and item.get("type") == "pr" else None
    linked = item.get("linked_task") if isinstance(item.get("linked_task"), dict) else {}
    changed = _when(item.get("changed_at"))
    created = _when(item.get("created_at"))      # when it was opened: the page's "Oldest first"
    quiet = (now - changed).days if changed is not None else None
    status = re.sub(r"^[^0-9A-Za-zÄÖÜäöü]+", "", _text(item.get("raw_state"))).strip()   # without its emoji
    return {"title": _text(item.get("title"))[:300], "repo": m.group(1) if m else None,
            "number": int(m.group(2)) if m else None,
            "type": item["type"] if item.get("type") in ("pr", "draft") else "issue",
            "state": _text(item.get("state")) or None, "status": status[:40] or None,
            "priority": _text(item.get("priority"))[:20] or None,
            "labels": [_text(x)[:40] for x in item.get("labels") or [] if _text(x)][:10], "people": people,
            "author": _text(item.get("author"))[:60] or None, "by_me": item.get("by_me") is True,
            "board": _text(board.get("name"))[:80] or None,
            "also_on": [_text(x)[:80] for x in item.get("also_on") or [] if _text(x)][:3],
            "pr": {"draft": pr.get("draft") is True, "review": _text(pr.get("review"))[:24] or None,
                   "checks": _text(pr.get("checks"))[:24] or None} if pr else None,
            "prs": [{"n": int(str(p["id"]).rsplit("#", 1)[-1]), "draft": bool(p.get("draft"))}
                    for p in item.get("prs") or [] if isinstance(p, dict) and str(p.get("id", "")).rsplit("#", 1)[-1].isdigit()][:3],
            "task": _text(linked.get("slug")) or None,
            "stream": bool(linked.get("stream")) and str(linked.get("path") or "work/streams/").startswith("work/streams/"),
            "untasked": item.get("untasked") is True,
            "changed": changed.isoformat(timespec="minutes") if changed else None,
            "created": created.isoformat(timespec="minutes") if created else None,
            "quiet": quiet if quiet is not None and quiet >= QUIET_DAYS else None,
            "note": _text(item.get("note")) or None}


def github_metrics(items: list, done: object, now: dt.datetime) -> list:
    """The figures above a github-work section: each {id, n} (and `days` for the oldest of your pull
    requests or the window of what you finished), in the order a dashboard shows them."""
    flags = [github_flags(i, now) for i in items]
    count = lambda flag: sum(1 for f in flags if flag in f)   # noqa: E731
    ages = [int(m.group(1)) for i in items if i.get("type") == "pr"
            for m in [PR_AGE_RE.search(_text(i.get("note")) or _text(i.get("raw_state")))] if m]
    out = [{"id": "open", "n": len(items)}, {"id": "mine", "n": count("mine")},
           {"id": "ask_review", "n": count("ask_review")},
           {"id": "my_pr", "n": count("my_pr"), **({"days": max(ages)} if ages else {})},
           {"id": "in_progress", "n": count("in_progress")}, {"id": "review", "n": count("review")},
           {"id": "blocked", "n": count("blocked")}, {"id": "quiet", "n": count("quiet"), "days": QUIET_DAYS}]
    if any("untasked" in i for i in items):    # left out when the tasks could not be read: no confident 0
        out.append({"id": "untasked", "n": count("untasked")})
    done = done if isinstance(done, dict) else {}
    for key in ("closed", "landed"):           # landed: your pull requests merged in the window
        if isinstance(done.get(key), int):
            out.append({"id": key, "n": done[key], "days": done.get("days") if isinstance(done.get("days"), int) else None})
    return out
ACCOUNT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}\Z")


TAG_MAX = 60


def _cut_word(text: str, cap: int) -> str:
    """`text` within `cap` characters: whole, or cut at the last space past its middle with an ellipsis, never mid word
    (a word longer than that is cut where it must)"""
    if len(text) <= cap:
        return text
    head = text[:cap - 1]
    space = head.rfind(" ")
    return (head[:space] if space > cap // 2 else head).rstrip(" ,;:") + "…"


def tags_of(value: object) -> dict | None:
    """A row's {label: value} for a dashboard's filter chips: up to 6 short strings, the rest dropped; a long value is
    cut at a word (_cut_word)."""
    if not isinstance(value, dict):
        return None
    out = {}
    for k, v in value.items():
        if isinstance(k, str) and isinstance(v, str) and 0 < len(k.strip()) <= 24 and v.strip():
            out[k.strip()] = _cut_word(v.strip(), TAG_MAX)
        if len(out) == 6:
            break
    return out or None


def task_board(item: dict, you=WHO_YOU) -> dict:
    """What a taskboard card of a task row says (the cockpit's `view: taskboard`): who has its next move (task_who, the
    rule Work's buckets keep), the step and its due day, the brief's goal and stand, the headline, the area, whether
    it is a stream, and the day its STATUS.md last changed"""
    nxt = _task_next(item)
    return {**task_who(item, you), "step": _text(nxt.get("what")) or None, "due": _text(nxt.get("due")) or None,
            "goal": _text(item.get("goal")) or None, "stand": _text(item.get("stand")) or None,
            "headline": _text(item.get("headline")) or None, "area": _text(item.get("area")) or None,
            "stream": item.get("stream") is True, "updated": _text(item.get("changed_at"))[:10] or None}


def _task_lines(item: dict) -> list:
    """What a dashboard shows when a task row is opened, each line with its kind (the dashboard
    labels it in its own language): origin, next, blocked, open steps, latest log rows."""
    lines = []
    if _text(item.get("origin")):
        lines.append({"kind": "origin", "text": _text(item["origin"])})
    nxt = item.get("next")
    if isinstance(nxt, dict):
        text = " · ".join(_text(nxt.get(k)) for k in ("what", "who", "due") if _text(nxt.get(k)))
    else:
        text = _text(nxt)
    if text:
        lines.append({"kind": "next", "text": text})
    if _text(item.get("blocked_by")):
        since = _text(item.get("blocked_since"))
        lines.append({"kind": "blocked", "text": _text(item["blocked_by"]) + (f" · {since}" if since else "")})
    if _text(item.get("quiet_until")):
        lines.append({"kind": "look", "text": _text(item["quiet_until"])})
    lines += [{"kind": "step", "text": _text(x)} for x in item.get("steps") or [] if _text(x)]
    lines += [{"kind": "log", "text": _text(x)} for x in item.get("log") or [] if _text(x)]
    return lines


# the marks of a github-work row that waits on you: assigned to you, your review asked, your own pull request
GITHUB_YOURS = ("mine", "ask_review", "my_pr")


def weighs(row: dict, provider: object = None) -> bool:
    """Whether a row counts on its page's tab: every one that is not dim; of a github-work section, which knows whose a
    card is, only what waits on you, so the tab never counts everybody's cards"""
    if row.get("tone") == "dim":
        return False
    return provider != "github-work" or any(f in GITHUB_YOURS for f in row.get("flags") or [])


def _page_section(section: dict, entry: dict, now: dt.datetime, labels: dict, root: Path | None = None,
                  marks: list = (), you=WHO_YOU) -> dict:
    kind = section.get("kind") or ""
    # Every row: a page pages itself; `items` is only the briefing's first few.
    items = [i for i in section.get("all") or section.get("items") or [] if isinstance(i, dict)]
    if kind == "commits":   # whoever committed today first
        items = sorted(items, key=_today_count, reverse=True)
    rows = [_page_row(kind, i, entry, now, labels, root, marks, you) for i in items]
    for r, i in zip(rows, items):
        # where the row comes from (cockpit origin.py): an inbox item's `from`, a task's origin, the section
        r["origin_raw"] = _text(i.get("from") if kind == "inbox" else i.get("origin") if kind == "tasks" else None)[:300] or None
        r["origin_section_kind"] = kind or None
        # an inbox item's key: a cockpit filing names its section there, a ref lives there too
        r["inbox_key"] = (_text(i.get("key")) or None) if kind == "inbox" else None
        r["origin_provider"] = _text(i.get("tracker") or section.get("provider")) or None
        if kind == "tracker" and i.get("about_task"):
            r["about_task"], r["about_kind"] = _text(i["about_task"]), _text(i.get("about_kind")) or None
    if kind == "calendar":
        mark_overlaps(rows)
    weight = sum(_today_count(i) for i in items) if kind == "commits" else \
        sum(1 for r in rows if weighs(r, section.get("provider")))
    if entry.get("badge") is False:   # listed, but not what the tab's number counts
        weight = 0
    return {"id": section["id"], "kind": kind, "title": section.get("title") or section["id"],
            "status": section.get("status") or "ok", "reason": _text(section.get("reason")),
            "alarm": entry.get("alarm") is True,
            # skipped by this run alone: it comes with the next full one, so a page never says this machine cannot run it
            **({"left_out": True} if section.get("left_out") is True else {}),
            # runs in the quick pass too: a dashboard reads it again after a step without a full run
            **({"quick": True} if section.get("quick") is True else {}),
            "empty": entry.get("empty") or labels["page_empty"], "items": rows,
            "total": section.get("total", len(rows)), "weight": weight,
            "bad": sum(1 for r in rows if r["tone"] == "bad"),
            # From the section's cache (`cache_minutes`): the time its source last answered.
            "as_of": _page_when(section["cached_at"], now, labels) if section.get("cached_at") else None,
            # a source that could not answer: its last kept rows, and why they are old
            **({"stale": (section["stale"]["note"] if section["stale"].get("note") else labels["stale_refreshing"] if section["stale"].get("refreshing")
                          else labels["stale_until"].format(until=section["stale"]["until"]) if section["stale"].get("until")
                          else labels["stale"])} if isinstance(section.get("stale"), dict) else {}),
            # a board summary (github-board, github-work): one entry per board, its open cards per state and,
            # for github-work, the person's switch (off, mine, all)
            **({"boards": boards_of(section["summary"])} if kind == "tracker" and isinstance(section.get("summary"), list)
               else {}),
            **({"metrics": github_metrics(items, section.get("metrics"), now)}
               if section.get("provider") == "github-work" else {}),
            **({"cal_figures": calendar_figures([{**r["cal"], "title": r["title"]} for r in rows], now)}
               if kind == "calendar" else {}),
            **({"view": entry["view"]} if entry.get("view") in PAGE_VIEWS[1:] else {}),
            # a row's steps as buttons of their own (a machine's power switches), not behind one menu
            **({"steps": "buttons"} if entry.get("steps") == "buttons" else {}),
            # set in the page's right column beside the main one (a page's log layout)
            **({"place": "rail"} if entry.get("place") == "rail" else {}),
            # nothing to say when it is empty: a dashboard leaves the section out instead of "nothing"
            **({"hide_empty": True} if entry.get("hide_empty") is True else {}),
            # kept on its page for what reads it there (an account's services, the badge, the alarm), drawn
            # only while one of its rows is a finding
            **({"hide_ok": True} if entry.get("hide_ok") is True else {})}



def _jev_of(page: dict) -> dict | None:
    """`jev:` of a page as {skip_sections, private}, text only; None when the page asks for no order"""
    jev = page.get("jev")
    if not isinstance(jev, dict):
        return None
    return {k: [x for x in jev.get(k) or [] if isinstance(x, str)] if isinstance(jev.get(k), list) else []
            for k in ("skip_sections", "private")}

def _card_problems(cards, sections, where: str) -> list:
    """`cards:` of a page: a list of {id, after}, every id a known card, every `after` a section of the page."""
    if not isinstance(cards, list) or not all(isinstance(c, dict) for c in cards):
        return [f"{where}: cards must be a list of {{id, after}}"]
    ids = {e if isinstance(e, str) else e.get("id") for e in sections or [] if isinstance(e, (str, dict))}
    out = []
    for c in cards:
        if c.get("id") not in PAGE_CARDS:
            out.append(f"{where}: cards: unknown card {c.get('id')} (costs, usage or noise)")
        elif c.get("after") is not None and c["after"] not in ids:
            out.append(f"{where}: cards: {c['id']} stands after {c['after']}, which is not a section of this page")
    return out


def pages(result: dict, profile: dict, root: Path | None = None) -> list:
    """The dashboard's pages beside the briefing: which section on which page, every row
    in the same columns. `view.pages` decides; without it a section's kind does, and a
    section no page names lands on the rest page, so nothing collected goes unseen. A page
    may stand under another (`under:`, no tab of its own); the parent names its sub pages
    in `subs`, the cockpit's own pages a profile places there (PLACED_PAGES) among them."""
    view = _cfg(profile)
    labels = _labels(view, profile.get("_language"))
    marks = marks_of(view)
    you = _you(profile)
    now = _when(result.get("collected_at")) or dt.datetime.now()
    sections = {s.get("id"): s for s in result.get("sections") or [] if isinstance(s, dict) and s.get("id")}
    plan = []   # (id, title, [entry], group, overview, jev)
    cards = {}  # page id -> its `cards:`, passed through as written (the dashboard places them)
    searches = set()  # the pages with `search: true`: a dashboard draws a search field above their sections
    unders = []  # (id, under) in the listed order: a page, or one of the cockpit's (PLACED_PAGES), under another
    configured = view.get("pages") if isinstance(view.get("pages"), list) else None
    if configured is not None:
        for page in configured:
            if not isinstance(page, dict) or not isinstance(page.get("id"), str):
                continue
            if isinstance(page.get("under"), str) and page["under"]:
                unders.append((page["id"], page["under"]))
            if page["id"] in PLACED_PAGES:
                continue
            entries = [{"id": e} if isinstance(e, str) else e for e in page.get("sections") or []
                       if isinstance(e, str) or (isinstance(e, dict) and isinstance(e.get("id"), str))]
            title = page.get("title") if isinstance(page.get("title"), str) else \
                labels.get(f"page_{page['id']}", page["id"])
            plan.append((page["id"], title, entries, page.get("group") if page.get("group") in PAGE_GROUPS else "main",
                         page.get("overview") is True, _jev_of(page)))
            if isinstance(page.get("cards"), list):
                cards[page["id"]] = page["cards"]
            if page.get("search") is True:
                searches.add(page["id"])
    else:
        for pid in DEFAULT_PAGES:
            plan.append((pid, labels[f"page_{pid}"],
                         [{"id": sid} for sid, s in sections.items()
                          if PAGE_OF_KIND.get(s.get("kind")) == pid and sid not in SETUP_SECTIONS
                          and not is_cockpit_section(sid)],
                         DEFAULT_PAGE_GROUP[pid], False, None))
    for page in _own_pages(profile):
        plan.append((page["id"], labels[f"page_{page['id']}"], page["sections"], page.get("group", "main"), False, None))
        if page.get("search"):
            searches.add(page["id"])
    # collected for something else (a file another page reads), shown nowhere
    skip = view.get("page_skip") if isinstance(view.get("page_skip"), list) else []
    placed = {e["id"] for _, _, entries, _, _, _ in plan for e in entries} | {x for x in skip if isinstance(x, str)}
    # the Setup page: what the profile did not place itself, on a page of its own, never on the rest page. A page
    # `setup` of the profile takes the rest only when it names a setup section itself; one that merely has that id
    # keeps its own, and the Setup page takes another id
    setup = [dict(e) for e in SETUP_ENTRIES if e["id"] in sections and e["id"] not in placed]
    if setup:
        own = next((p for p in plan if p[0] == SETUP_PAGE and any(e["id"] in SETUP_SECTIONS for e in p[2])), None)
        if own is not None:
            own[2].extend(setup)
        else:
            pid = SETUP_PAGE if all(p[0] != SETUP_PAGE for p in plan) else SETUP_PAGE_ALT
            plan.append((pid, labels["page_setup"], setup, SETUP_GROUP, False, None))
        placed |= {e["id"] for e in setup}
    if configured is None or view.get("page_rest", "show") != "hide":
        rest = [{"id": sid} for sid, s in sections.items()
                if sid not in placed and s.get("kind") not in BRIEFING_KINDS]
        plan.append((REST_PAGE, labels["page_more"], rest, "more", False, None))
    out = []
    for pid, title, entries, group, overview, jev in plan:
        built = [_page_section(sections[e["id"]], e, now, labels, root, marks, you) for e in entries if e["id"] in sections]
        if built and configured is None and pid == "dates" and all(
                sections[e["id"]].get("status") == "skipped" and not sections[e["id"]].get("left_out")
                for e in entries if e["id"] in sections):
            continue        # no calendar tool on this machine: a tab nobody asked for would hold only that sentence
        if built:
            out.append({"id": pid, "title": title, "sections": built, "group": group, **({"overview": True} if overview else {}),
                        **({"jev": jev} if jev is not None else {}), **({"cards": cards[pid]} if pid in cards else {}),
                        **({"search": True} if pid in searches else {})})
    # a page under another has no tab: the parent names its sub pages in the listed order (`subs`), a sub page
    # without a section of its own is none, and neither side may be a page without a tab (group work or day)
    shown = {p["id"]: p for p in out if p["group"] not in ("work", "day", ROOMS_GROUP)}
    below = {pid for pid, _ in unders}
    for pid, under in unders:
        if under in shown and under not in below and (pid in PLACED_PAGES or pid in shown) \
                and pid not in shown[under].get("subs", []):
            if pid in shown:
                shown[pid]["under"] = under
            shown[under].setdefault("subs", []).append(pid)
    return out


def _own_pages(profile: dict) -> list:
    """The cockpit's Briefing and Log where the profile has no such page (briefing.py with_cockpit_pages)"""
    return [p for p in profile.get("_cockpit_pages") or [] if isinstance(p, dict)]


def page_catalog(profile: dict) -> list:
    """Every page a dashboard draws from this profile and the sections it names, before any run: the list a dashboard
    offers to switch off on one machine (the cockpit's Settings, On this machine). The pages of `view.pages` in their
    order (without it the pages by kind), then the rest page with what no page names. The cockpit's own placed pages
    (PLACED_PAGES) and the Setup page are not in it; a section the profile does not have is left out, as pages() does."""
    view = _cfg(profile)
    labels = _labels(view, profile.get("_language"))
    by_id = {str(s.get("id") or s.get("kind")): s for s in profile.get("sections") or [] if isinstance(s, dict)}

    def entry(sid: str) -> dict:
        s = by_id[sid]
        title = s.get("title") if isinstance(s.get("title"), str) and s.get("title") else sid.replace("-", " ").capitalize()
        return {"id": sid, "title": title, "kind": s.get("kind")}
    out = []
    configured = view.get("pages") if isinstance(view.get("pages"), list) else None
    if configured is not None:
        for page in configured:
            if not isinstance(page, dict) or not isinstance(page.get("id"), str) or page["id"] in PLACED_PAGES:
                continue
            ids = [e if isinstance(e, str) else e.get("id") for e in page.get("sections") or []
                   if isinstance(e, str) or (isinstance(e, dict) and isinstance(e.get("id"), str))]
            ids = [x for x in dict.fromkeys(ids) if x in by_id]
            if not ids:
                continue
            title = page.get("title") if isinstance(page.get("title"), str) else labels.get(f"page_{page['id']}", page["id"])
            out.append({"id": page["id"], "title": title, "sections": [entry(x) for x in ids],
                        "group": page.get("group") if page.get("group") in PAGE_GROUPS else "main",
                        "under": page.get("under") if isinstance(page.get("under"), str) and page.get("under") else None})
    else:
        for pid in DEFAULT_PAGES:
            ids = [x for x, s in by_id.items() if PAGE_OF_KIND.get(s.get("kind")) == pid and x not in SETUP_SECTIONS
                   and not is_cockpit_section(x)]
            if ids:
                out.append({"id": pid, "title": labels[f"page_{pid}"], "sections": [entry(x) for x in ids],
                            "group": DEFAULT_PAGE_GROUP[pid], "under": None})
    for page in _own_pages(profile):
        ids = [e["id"] for e in page["sections"] if e["id"] in by_id]
        if ids:
            out.append({"id": page["id"], "title": labels[f"page_{page['id']}"], "sections": [entry(x) for x in ids],
                        "group": page.get("group", "main"), "under": None})
    skip = view.get("page_skip") if isinstance(view.get("page_skip"), list) else []
    placed = {x["id"] for p in out for x in p["sections"]} | {x for x in skip if isinstance(x, str)} | set(SETUP_SECTIONS)
    if configured is None or view.get("page_rest", "show") != "hide":
        rest = [x for x, s in by_id.items() if x not in placed and s.get("kind") not in BRIEFING_KINDS]
        if rest:
            out.append({"id": REST_PAGE, "title": labels["page_more"], "sections": [entry(x) for x in rest],
                        "group": "more", "under": None})
    return out


def switched_off(profile: dict, pages_off=(), sections_off=()) -> dict:
    """The profile as one machine wants it (the cockpit's views.json, `collect --skip-page/--skip-section`). A section
    switched off is not run at all, so it stands nowhere, the briefing included. A page switched off, and every page
    under it, leaves the dashboard; its sections are not run either unless a page still on names them, or the
    briefing page shows their kind itself (BRIEFING_KINDS): those still run and stand on no page (`page_skip`).
    An id the profile no longer has changes nothing."""
    catalog = page_catalog(profile)
    known = {p["id"] for p in catalog}
    off = set(pages_off) & known
    # a folder switched off takes its sub pages with it
    off |= {p["id"] for p in catalog if p["under"] in off}
    if not off and not set(sections_off):
        return profile
    kinds = {x["id"]: x["kind"] for p in catalog for x in p["sections"]}
    shown = {x["id"] for p in catalog if p["id"] not in off for x in p["sections"]}
    hidden = {x["id"] for p in catalog if p["id"] in off for x in p["sections"]} - shown
    drop = set(sections_off) | {x for x in hidden if kinds.get(x) not in BRIEFING_KINDS}
    view = dict(_cfg(profile))
    if isinstance(view.get("pages"), list):
        view["pages"] = [p for p in view["pages"] if not (isinstance(p, dict) and p.get("id") in off)]
    kept = sorted(hidden - drop)
    if kept:
        view["page_skip"] = [*(view.get("page_skip") if isinstance(view.get("page_skip"), list) else []), *kept]
    sections = [s for s in profile.get("sections") or [] if not (isinstance(s, dict) and str(s.get("id") or s.get("kind")) in drop)]
    own = {"_cockpit_pages": [p for p in _own_pages(profile) if p["id"] not in off]} if "_cockpit_pages" in profile else {}
    return {**profile, "sections": sections, **own, **({"view": view} if view or "view" in profile else {})}
