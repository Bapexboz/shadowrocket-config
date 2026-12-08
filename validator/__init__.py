"""Shadowrocket configuration parser and validator package."""

from __future__ import annotations

from .checks import Issue, ValidationResult, validate_config
from .parser import (
    BUILTIN_POLICIES,
    KNOWN_SECTIONS,
    ParsedConfig,
    parse_file,
    parse_text,
)

__all__ = [
    "BUILTIN_POLICIES",
    "Issue",
    "KNOWN_SECTIONS",
    "ParsedConfig",
    "ValidationResult",
    "parse_file",
    "parse_text",
    "validate_config",
]
