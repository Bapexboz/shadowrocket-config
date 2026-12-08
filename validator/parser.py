"""Parser for Shadowrocket `.conf` configuration files.

Uses only the Python 3 standard library.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

KNOWN_SECTIONS: frozenset[str] = frozenset(
    {"General", "Proxy Group", "Rule", "Host", "URL Rewrite", "MITM"}
)

BUILTIN_POLICIES: frozenset[str] = frozenset({"DIRECT", "PROXY", "REJECT"})


@dataclass(frozen=True)
class SectionHeader:
    name: str
    line_no: int


@dataclass(frozen=True)
class GeneralEntry:
    key: str
    value: str
    line_no: int
    raw: str


@dataclass(frozen=True)
class ProxyGroup:
    name: str
    group_type: str
    members: tuple[str, ...]
    policy_select_name: Optional[str]
    options: dict[str, str]
    line_no: int
    raw: str


@dataclass(frozen=True)
class RuleEntry:
    rule_type: str
    value: Optional[str]
    policy: Optional[str]
    extras: tuple[str, ...]
    line_no: int
    raw: str


@dataclass(frozen=True)
class HostEntry:
    domain: str
    value: Optional[str]
    line_no: int
    raw: str


@dataclass(frozen=True)
class UrlRewriteEntry:
    parts: tuple[str, ...]
    line_no: int
    raw: str


@dataclass(frozen=True)
class MitmEntry:
    key: str
    value: str
    line_no: int
    raw: str


@dataclass
class ParsedConfig:
    path: Optional[Path] = None
    total_lines: int = 0
    sections: list[SectionHeader] = field(default_factory=list)
    general: list[GeneralEntry] = field(default_factory=list)
    proxy_groups: list[ProxyGroup] = field(default_factory=list)
    rules: list[RuleEntry] = field(default_factory=list)
    hosts: list[HostEntry] = field(default_factory=list)
    url_rewrites: list[UrlRewriteEntry] = field(default_factory=list)
    mitm: list[MitmEntry] = field(default_factory=list)
    parse_errors: list[tuple[int, str]] = field(default_factory=list)


def parse_text(text: str, path: Optional[Path] = None) -> ParsedConfig:
    """Parse Shadowrocket `.conf` text into a structured `ParsedConfig`."""
    lines = text.splitlines()
    config = ParsedConfig(path=path, total_lines=len(lines))
    current_section: Optional[str] = None

    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("[") and stripped.endswith("]"):
            inner = stripped[1:-1].strip()
            if inner:
                config.sections.append(SectionHeader(name=inner, line_no=line_no))
                current_section = inner
                continue

        if current_section is None:
            config.parse_errors.append(
                (line_no, f"Content before any section header: {stripped}")
            )
            continue

        if current_section == "General":
            key, sep, value = stripped.partition("=")
            if not sep:
                config.parse_errors.append(
                    (line_no, f"Malformed [General] entry (missing '='): {stripped}")
                )
                continue
            key_clean = key.strip()
            if not key_clean:
                config.parse_errors.append(
                    (line_no, f"Malformed [General] entry (empty key): {stripped}")
                )
                continue
            config.general.append(
                GeneralEntry(
                    key=key_clean,
                    value=value.strip(),
                    line_no=line_no,
                    raw=line,
                )
            )

        elif current_section == "Proxy Group":
            left, sep, rhs = stripped.partition("=")
            name = left.strip()
            if not sep or not name:
                config.parse_errors.append(
                    (line_no, f"Malformed [Proxy Group] entry: {stripped}")
                )
                continue
            tokens = [tok.strip() for tok in rhs.split(",")]
            group_type = tokens[0] if tokens else ""
            members: list[str] = []
            options: dict[str, str] = {}
            policy_select_name: Optional[str] = None
            for tok in tokens[1:]:
                if not tok:
                    continue
                if "=" in tok:
                    opt_k, _, opt_v = tok.partition("=")
                    k_clean = opt_k.strip()
                    v_clean = opt_v.strip()
                    options[k_clean] = v_clean
                    if k_clean == "policy-select-name":
                        policy_select_name = v_clean
                else:
                    members.append(tok)
            config.proxy_groups.append(
                ProxyGroup(
                    name=name,
                    group_type=group_type,
                    members=tuple(members),
                    policy_select_name=policy_select_name,
                    options=options,
                    line_no=line_no,
                    raw=line,
                )
            )

        elif current_section == "Rule":
            tokens = stripped.split(",")
            rule_type = tokens[0].strip()
            if rule_type == "FINAL":
                value: Optional[str] = None
                policy: Optional[str] = (
                    tokens[1].strip()
                    if len(tokens) >= 2 and tokens[1].strip()
                    else None
                )
                extras = tuple(t.strip() for t in tokens[2:])
            else:
                value = tokens[1] if len(tokens) >= 2 else None
                policy = (
                    tokens[2].strip()
                    if len(tokens) >= 3 and tokens[2].strip()
                    else None
                )
                extras = tuple(t.strip() for t in tokens[3:])
            config.rules.append(
                RuleEntry(
                    rule_type=rule_type,
                    value=value,
                    policy=policy,
                    extras=extras,
                    line_no=line_no,
                    raw=line,
                )
            )

        elif current_section == "Host":
            left, sep, right = stripped.partition("=")
            domain = left.strip()
            host_value: Optional[str] = right.strip() if sep else None
            config.hosts.append(
                HostEntry(
                    domain=domain,
                    value=host_value,
                    line_no=line_no,
                    raw=line,
                )
            )

        elif current_section == "URL Rewrite":
            config.url_rewrites.append(
                UrlRewriteEntry(
                    parts=tuple(stripped.split()),
                    line_no=line_no,
                    raw=line,
                )
            )

        elif current_section == "MITM":
            key, sep, value = stripped.partition("=")
            if not sep:
                config.parse_errors.append(
                    (line_no, f"Malformed [MITM] entry (missing '='): {stripped}")
                )
                continue
            key_clean = key.strip()
            if not key_clean:
                config.parse_errors.append(
                    (line_no, f"Malformed [MITM] entry (empty key): {stripped}")
                )
                continue
            config.mitm.append(
                MitmEntry(
                    key=key_clean,
                    value=value.strip(),
                    line_no=line_no,
                    raw=line,
                )
            )

        else:
            # Unknown section: header recorded in `sections`, body lines ignored.
            continue

    return config


def parse_file(path: str | Path) -> ParsedConfig:
    """Read a UTF-8 Shadowrocket `.conf` file from disk and parse it."""
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    return parse_text(text, path=file_path)


__all__ = [
    "KNOWN_SECTIONS",
    "BUILTIN_POLICIES",
    "SectionHeader",
    "GeneralEntry",
    "ProxyGroup",
    "RuleEntry",
    "HostEntry",
    "UrlRewriteEntry",
    "MitmEntry",
    "ParsedConfig",
    "parse_text",
    "parse_file",
]
