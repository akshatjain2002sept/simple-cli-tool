#!/usr/bin/env python3
"""Fixed-window rate limiter CLI tool."""

import argparse
import sys
from collections import defaultdict
from typing import Iterable


def get_window_id(timestamp: float, window_size: float) -> int:
    """Return the window index for a timestamp."""
    return int(timestamp // window_size)


def rate_limit(
    timestamps: list[float],
    max_requests: int,
    window_size: float,
) -> list[bool]:
    """
    Evaluate each timestamp against fixed-window rate limit.

    Returns list of decisions: True=ALLOW, False=BLOCK.
    """
    window_counts: dict[int, int] = defaultdict(int)
    decisions: list[bool] = []

    for ts in timestamps:
        window_id = get_window_id(ts, window_size)
        if window_counts[window_id] < max_requests:
            window_counts[window_id] += 1
            decisions.append(True)
        else:
            decisions.append(False)

    return decisions


def parse_timestamps(lines: Iterable[str]) -> list[float]:
    """
    Parse input lines to float timestamps.

    Raises ValueError on invalid input (non-numeric or negative).
    """
    timestamps: list[float] = []

    for line_num, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue

        try:
            ts = float(stripped)
        except ValueError:
            raise ValueError(f"Invalid timestamp on line {line_num}: {stripped!r}")

        if ts < 0:
            raise ValueError(f"Negative timestamp on line {line_num}: {ts}")

        timestamps.append(ts)

    return timestamps


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns exit code 0 on success, 1 on error."""
    parser = argparse.ArgumentParser(
        description="Simulate fixed-window rate limiting decisions."
    )
    parser.add_argument(
        "N",
        type=int,
        help="Maximum requests allowed per window",
    )
    parser.add_argument(
        "T",
        type=float,
        help="Window size in seconds",
    )
    parser.add_argument(
        "FILE",
        nargs="?",
        default=None,
        help="Input file with timestamps (default: stdin, use '-' for explicit stdin)",
    )

    args = parser.parse_args(argv)

    # Validate arguments
    if args.N < 0:
        print(f"Error: N must be non-negative, got {args.N}", file=sys.stderr)
        return 1

    if args.T <= 0:
        print(f"Error: T must be positive, got {args.T}", file=sys.stderr)
        return 1

    # Determine input source
    try:
        if args.FILE is None or args.FILE == "-":
            lines = sys.stdin
        else:
            try:
                lines = open(args.FILE, "r")
            except FileNotFoundError:
                print(f"Error: File not found: {args.FILE}", file=sys.stderr)
                return 1

        # Parse timestamps
        try:
            timestamps = parse_timestamps(lines)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        finally:
            if args.FILE is not None and args.FILE != "-":
                lines.close()

        # Evaluate rate limits
        decisions = rate_limit(timestamps, args.N, args.T)

        # Output decisions
        allowed = 0
        blocked = 0
        for decision in decisions:
            if decision:
                print("ALLOW")
                allowed += 1
            else:
                print("BLOCK")
                blocked += 1

        # Output summary
        print(f"total={len(decisions)}")
        print(f"allowed={allowed}")
        print(f"blocked={blocked}")

        return 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
