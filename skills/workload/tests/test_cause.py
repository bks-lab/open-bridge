"""The cause of a failed run, read out of the run's own output.

A failure message that says only "run failed (exit 1)" sends a person to a log
to find out what they could have been told. On 2026-12-01 a scheduled run
failed four times in a row because the CLI it calls had lost its login; the
message said "exit 1, read the output", and the output file was never looked
at by the notifier. These tests pin the one line the notifier now picks.
"""
from __future__ import annotations

import unittest

from tests.conftest import MachineGuard, mod

cause = mod("engine.cause")


class TheLineThatNamesTheCause(MachineGuard):

    def test_an_empty_output_names_nothing(self):
        self.assertEqual(cause.extract(""), "")
        self.assertEqual(cause.extract("\n\n  \n"), "")

    def test_the_error_line_wins_over_the_exit_code_echo_after_it(self):
        out = ("Tue Dec  1 06:00:05 CET 2026: executor started\n"
               "Failed to authenticate: this login reached its time limit and cannot be renewed.\n"
               "Tue Dec  1 06:00:08 CET 2026: FEHLER - Exit Code 1\n")
        self.assertEqual(
            cause.extract(out),
            "Failed to authenticate: this login reached its time limit and cannot be renewed.")

    def test_a_traceback_is_named_by_its_last_line(self):
        out = ("Traceback (most recent call last):\n"
               '  File "x.py", line 3, in <module>\n'
               "    main()\n"
               "KeyError: 'token_url'\n")
        self.assertEqual(cause.extract(out), "KeyError: 'token_url'")

    def test_a_leading_timestamp_is_dropped(self):
        self.assertEqual(cause.extract("2026-12-01T08:00:07Z error: disk full\n"),
                         "error: disk full")
        self.assertEqual(cause.extract("Tue Dec  1 06:00:08 CET 2026: error: disk full\n"),
                         "error: disk full")

    def test_without_an_error_word_the_last_line_is_named(self):
        self.assertEqual(cause.extract("starting\nwaiting for the lock\n"),
                         "waiting for the lock")

    def test_only_exit_code_echoes_name_nothing(self):
        self.assertEqual(cause.extract("FEHLER - Exit Code 1\nexit status 1\n"), "")

    def test_terminal_colours_are_removed(self):
        self.assertEqual(cause.extract("\x1b[31merror: no space left\x1b[0m\n"),
                         "error: no space left")

    def test_a_secret_never_leaves_in_a_message(self):
        got = cause.extract("error: request failed with Authorization: Bearer abc.def.ghi\n")
        self.assertNotIn("abc.def.ghi", got)
        got = cause.extract("fatal: token=ghp_0123456789abcdefghijABCDEFGHIJ012345 refused\n")
        self.assertNotIn("ghp_0123456789", got)
        got = cause.extract("error: key sk-ant-api03-SECRETSECRET rejected\n")
        self.assertNotIn("SECRETSECRET", got)

    def test_a_long_line_is_cut_to_fit_a_message(self):
        got = cause.extract("error: " + "x" * 500 + "\n")
        self.assertLessEqual(len(got), cause.MAX_LEN)
        self.assertTrue(got.endswith("…"))


class AKnownCauseIsNamedInPlainWords(MachineGuard):

    def test_an_expired_claude_login_is_recognised(self):
        self.assertEqual(cause.known(
            "Failed to authenticate: this login reached its time limit and cannot be renewed. "
            "Run `claude auth login` to sign in again"), "claude_login")

    def test_a_github_login_problem_is_recognised(self):
        self.assertEqual(cause.known("HTTP 401: Bad credentials (https://api.github.com/graphql)"),
                         "github_auth")

    def test_an_unreachable_network_is_recognised(self):
        self.assertEqual(cause.known("curl: (6) Could not resolve host: api.example.com"),
                         "network")

    def test_anything_else_is_not_guessed(self):
        self.assertEqual(cause.known("KeyError: 'token_url'"), "")
        self.assertEqual(cause.known(""), "")


if __name__ == "__main__":
    unittest.main()
