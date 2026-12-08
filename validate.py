#!/usr/bin/env python3
"""CLI entrypoint for validating Shadowrocket configuration files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from validator.checks import ValidationResult, validate_config
from validator.parser import parse_file

DEFAULT_CONFIG_PATH = "Shadowrocket.conf"


def format_report(result: ValidationResult, config_path: str | Path) -> str:
    """Format a ValidationResult as a human-readable validation report."""
    errors = sorted(
        result.errors,
        key=lambda issue: (issue.line_no, issue.code, issue.message),
    )
    warnings = sorted(
        result.warnings,
        key=lambda issue: (issue.line_no, issue.code, issue.message),
    )
    local_nodes = list(result.local_nodes)

    lines: list[str] = [
        f"Validation report: {config_path}",
        "",
        f"ERROR ({len(errors)}):",
    ]
    if errors:
        for issue in errors:
            lines.append(f"  Line {issue.line_no}: [{issue.code}] {issue.message}")
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append(f"WARNING ({len(warnings)}):")
    if warnings:
        for issue in warnings:
            lines.append(f"  Line {issue.line_no}: [{issue.code}] {issue.message}")
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append(f"LOCAL NODES ({len(local_nodes)}):")
    if local_nodes:
        for node_name in local_nodes:
            lines.append(f"  - {node_name}")
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append(
        f"Summary: {len(errors)} error(s), {len(warnings)} warning(s), "
        f"{len(local_nodes)} local node(s)"
    )
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="validate.py",
        description="Validate a Shadowrocket .conf configuration file.",
    )
    parser.add_argument(
        "config_path",
        nargs="?",
        default=DEFAULT_CONFIG_PATH,
        help=f"Path to the Shadowrocket configuration file (default: {DEFAULT_CONFIG_PATH}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the Shadowrocket config validator CLI and return an exit code."""
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        if exc.code is None:
            return 0
        return exc.code if isinstance(exc.code, int) else 1

    raw_path: str = args.config_path
    if not raw_path:
        print("Error: Configuration file path cannot be empty.", file=sys.stderr)
        return 2

    config_path = Path(raw_path)
    if config_path.is_dir():
        print(
            f"Error: Configuration path is a directory, not a file: {raw_path}",
            file=sys.stderr,
        )
        return 2

    try:
        parsed = parse_file(config_path)
    except FileNotFoundError:
        print(f"Error: Configuration file not found: {raw_path}", file=sys.stderr)
        return 2
    except IsADirectoryError:
        print(
            f"Error: Configuration path is a directory, not a file: {raw_path}",
            file=sys.stderr,
        )
        return 2
    except PermissionError:
        print(
            f"Error: Permission denied reading configuration file: {raw_path}",
            file=sys.stderr,
        )
        return 2
    except UnicodeDecodeError as exc:
        print(
            f"Error: Configuration file is not valid UTF-8 ({raw_path}): {exc}",
            file=sys.stderr,
        )
        return 2
    except OSError as exc:
        print(
            f"Error: Unable to read configuration file '{raw_path}': {exc}",
            file=sys.stderr,
        )
        return 2

    result = validate_config(parsed)
    print(format_report(result, raw_path))
    return 1 if result.has_errors else 0


if __name__ == "__main__":
    sys.exit(main())
