#!/usr/bin/env python3
"""Unit tests for fixed-window rate limiter CLI."""

import io
import sys
import tempfile
import unittest
from pathlib import Path

from ratelimit import get_window_id, rate_limit, parse_timestamps, main


class TestGetWindowId(unittest.TestCase):
    """Tests for get_window_id function."""

    def test_window_zero(self):
        self.assertEqual(get_window_id(0.0, 10.0), 0)
        self.assertEqual(get_window_id(5.0, 10.0), 0)
        self.assertEqual(get_window_id(9.9, 10.0), 0)

    def test_window_boundary(self):
        # Exactly on boundary belongs to next window
        self.assertEqual(get_window_id(10.0, 10.0), 1)
        self.assertEqual(get_window_id(20.0, 10.0), 2)

    def test_fractional_window_size(self):
        self.assertEqual(get_window_id(0.4, 0.5), 0)
        self.assertEqual(get_window_id(0.5, 0.5), 1)
        self.assertEqual(get_window_id(1.0, 0.5), 2)


class TestRateLimit(unittest.TestCase):
    """Tests for rate_limit function."""

    def test_empty_input(self):
        result = rate_limit([], 5, 10.0)
        self.assertEqual(result, [])

    def test_single_allow(self):
        result = rate_limit([1.0], 1, 10.0)
        self.assertEqual(result, [True])

    def test_single_block_n_zero(self):
        result = rate_limit([1.0], 0, 10.0)
        self.assertEqual(result, [False])

    def test_exact_capacity(self):
        result = rate_limit([0.0, 1.0, 2.0], 3, 10.0)
        self.assertEqual(result, [True, True, True])

    def test_over_capacity(self):
        result = rate_limit([0.0, 1.0, 2.0, 3.0], 2, 10.0)
        self.assertEqual(result, [True, True, False, False])

    def test_window_boundary_different_windows(self):
        # 9.9 in window 0, 10.0 in window 1
        result = rate_limit([9.9, 10.0], 1, 10.0)
        self.assertEqual(result, [True, True])

    def test_multiple_windows(self):
        # N=1, T=10: windows 0, 0, 1, 1
        result = rate_limit([0.5, 5.0, 10.5, 15.0], 1, 10.0)
        self.assertEqual(result, [True, False, True, False])

    def test_unsorted_input(self):
        # 15.0 -> window 1, 5.0 -> window 0, 25.0 -> window 2, 5.5 -> window 0
        result = rate_limit([15.0, 5.0, 25.0, 5.5], 1, 10.0)
        self.assertEqual(result, [True, True, True, False])


class TestParseTimestamps(unittest.TestCase):
    """Tests for parse_timestamps function."""

    def test_valid_input(self):
        lines = ["1.0", "2.5", "3.0"]
        result = parse_timestamps(lines)
        self.assertEqual(result, [1.0, 2.5, 3.0])

    def test_blank_lines_ignored(self):
        lines = ["1.0", "", "2.0", "  ", "3.0"]
        result = parse_timestamps(lines)
        self.assertEqual(result, [1.0, 2.0, 3.0])

    def test_whitespace_stripped(self):
        lines = ["  1.0  ", "\t2.0\t"]
        result = parse_timestamps(lines)
        self.assertEqual(result, [1.0, 2.0])

    def test_integer_input(self):
        lines = ["1", "2", "3"]
        result = parse_timestamps(lines)
        self.assertEqual(result, [1.0, 2.0, 3.0])

    def test_invalid_non_numeric(self):
        lines = ["1.0", "abc", "2.0"]
        with self.assertRaises(ValueError) as ctx:
            parse_timestamps(lines)
        self.assertIn("line 2", str(ctx.exception))
        self.assertIn("abc", str(ctx.exception))

    def test_negative_timestamp(self):
        lines = ["1.0", "-5.0"]
        with self.assertRaises(ValueError) as ctx:
            parse_timestamps(lines)
        self.assertIn("Negative", str(ctx.exception))
        self.assertIn("-5.0", str(ctx.exception))

    def test_empty_input(self):
        result = parse_timestamps([])
        self.assertEqual(result, [])


class TestMain(unittest.TestCase):
    """Integration tests for main CLI function."""

    def test_basic_usage(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("0.0\n1.0\n2.0\n")
            f.flush()
            temp_path = f.name

        try:
            captured = io.StringIO()
            old_stdout = sys.stdout
            sys.stdout = captured

            result = main(["2", "10.0", temp_path])

            sys.stdout = old_stdout
            output = captured.getvalue()

            self.assertEqual(result, 0)
            lines = output.strip().split("\n")
            self.assertEqual(lines[0], "ALLOW")
            self.assertEqual(lines[1], "ALLOW")
            self.assertEqual(lines[2], "BLOCK")
            self.assertEqual(lines[3], "total=3")
            self.assertEqual(lines[4], "allowed=2")
            self.assertEqual(lines[5], "blocked=1")
        finally:
            Path(temp_path).unlink()

    def test_empty_input(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("")
            f.flush()
            temp_path = f.name

        try:
            captured = io.StringIO()
            old_stdout = sys.stdout
            sys.stdout = captured

            result = main(["5", "10.0", temp_path])

            sys.stdout = old_stdout
            output = captured.getvalue()

            self.assertEqual(result, 0)
            lines = output.strip().split("\n")
            self.assertEqual(lines[0], "total=0")
            self.assertEqual(lines[1], "allowed=0")
            self.assertEqual(lines[2], "blocked=0")
        finally:
            Path(temp_path).unlink()

    def test_t_zero_error(self):
        captured = io.StringIO()
        old_stderr = sys.stderr
        sys.stderr = captured

        result = main(["1", "0", "-"])

        sys.stderr = old_stderr

        self.assertEqual(result, 1)
        self.assertIn("T must be positive", captured.getvalue())

    def test_negative_t_error(self):
        captured = io.StringIO()
        old_stderr = sys.stderr
        sys.stderr = captured

        result = main(["1", "-5", "-"])

        sys.stderr = old_stderr

        self.assertEqual(result, 1)
        self.assertIn("T must be positive", captured.getvalue())

    def test_negative_n_error(self):
        captured = io.StringIO()
        old_stderr = sys.stderr
        sys.stderr = captured

        result = main(["-1", "10", "-"])

        sys.stderr = old_stderr

        self.assertEqual(result, 1)
        self.assertIn("N must be non-negative", captured.getvalue())

    def test_file_not_found_error(self):
        captured = io.StringIO()
        old_stderr = sys.stderr
        sys.stderr = captured

        result = main(["1", "10", "nonexistent_file.txt"])

        sys.stderr = old_stderr

        self.assertEqual(result, 1)
        self.assertIn("File not found", captured.getvalue())

    def test_stdin_explicit(self):
        old_stdin = sys.stdin
        sys.stdin = io.StringIO("1.0\n2.0\n")

        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured

        result = main(["1", "10.0", "-"])

        sys.stdout = old_stdout
        sys.stdin = old_stdin
        output = captured.getvalue()

        self.assertEqual(result, 0)
        lines = output.strip().split("\n")
        self.assertEqual(lines[0], "ALLOW")
        self.assertEqual(lines[1], "BLOCK")

    def test_stdin_default(self):
        old_stdin = sys.stdin
        sys.stdin = io.StringIO("1.0\n")

        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured

        result = main(["1", "10.0"])

        sys.stdout = old_stdout
        sys.stdin = old_stdin
        output = captured.getvalue()

        self.assertEqual(result, 0)
        lines = output.strip().split("\n")
        self.assertEqual(lines[0], "ALLOW")


if __name__ == "__main__":
    unittest.main()
