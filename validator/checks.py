"""Validation checks for parsed Shadowrocket configuration files."""

from __future__ import annotations

from dataclasses import dataclass, field
import ipaddress
import re
from typing import Literal, Optional

from .parser import BUILTIN_POLICIES, KNOWN_SECTIONS, ParsedConfig

Severity = Literal["ERROR", "WARNING"]

_GEOIP_RE = re.compile(r"[A-Za-z]{2}")
_ASCII_DIGITS_RE = re.compile(r"[0-9]+")


@dataclass(frozen=True)
class Issue:
    """A single validation error or warning tied to a 1-based line number."""

    severity: Severity
    code: str
    line_no: int
    message: str


@dataclass
class ValidationResult:
    """Aggregated validation issues and discovered local proxy nodes."""

    issues: list[Issue] = field(default_factory=list)
    local_nodes: list[str] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == "ERROR"]

    @property
    def warnings(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == "WARNING"]

    @property
    def has_errors(self) -> bool:
        return any(issue.severity == "ERROR" for issue in self.issues)


def _is_valid_ruleset_url(value: Optional[str]) -> bool:
    if not value or any(ch.isspace() for ch in value):
        return False
    if value.startswith("http://"):
        rest = value[len("http://") :]
    elif value.startswith("https://"):
        rest = value[len("https://") :]
    else:
        return False
    if not rest:
        return False
    host_part = rest.split("/", 1)[0]
    return bool(host_part)


def _is_valid_domain(value: Optional[str]) -> bool:
    if value is None or value == "":
        return False
    return not any(ch.isspace() for ch in value)


def _normalize_domain(value: str) -> str:
    return value.lstrip(".").lower()


def _domain_suffix_candidates(domain_norm: str) -> list[str]:
    candidates = [domain_norm]
    idx = domain_norm.find(".")
    while idx != -1:
        suffix = domain_norm[idx + 1 :]
        if suffix:
            candidates.append(suffix)
        idx = domain_norm.find(".", idx + 1)
    return candidates


def _is_valid_geoip(value: Optional[str]) -> bool:
    if value is None:
        return False
    return _GEOIP_RE.fullmatch(value) is not None


def _is_valid_host_value(value: Optional[str]) -> bool:
    if not value or any(ch.isspace() for ch in value):
        return False
    if value.startswith("server:"):
        return len(value) > len("server:")
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _check_sections(config: ParsedConfig, issues: list[Issue]) -> None:
    for section in config.sections:
        if section.name not in KNOWN_SECTIONS:
            issues.append(
                Issue(
                    severity="WARNING",
                    code="UNKNOWN_SECTION",
                    line_no=section.line_no,
                    message=f"Unknown section [{section.name}]",
                )
            )


def _check_proxy_groups(
    config: ParsedConfig, issues: list[Issue]
) -> tuple[dict[str, int], list[str]]:
    first_group_line: dict[str, int] = {}
    for group in config.proxy_groups:
        if group.name in first_group_line:
            issues.append(
                Issue(
                    severity="ERROR",
                    code="DUPLICATE_GROUP",
                    line_no=group.line_no,
                    message=(
                        f"Duplicate proxy group {group.name!r} "
                        f"(first defined on line {first_group_line[group.name]})"
                    ),
                )
            )
        else:
            first_group_line[group.name] = group.line_no

        if (
            group.policy_select_name is not None
            and group.policy_select_name not in group.members
        ):
            issues.append(
                Issue(
                    severity="ERROR",
                    code="INVALID_POLICY_SELECT_NAME",
                    line_no=group.line_no,
                    message=(
                        f"Proxy group {group.name!r} has policy-select-name "
                        f"{group.policy_select_name!r}, which is not in its member list"
                    ),
                )
            )

    defined_group_names = set(first_group_line)
    local_nodes: list[str] = []
    seen_local_nodes: set[str] = set()
    for group in config.proxy_groups:
        for member in group.members:
            if (
                member
                and member not in BUILTIN_POLICIES
                and member not in defined_group_names
                and member not in seen_local_nodes
            ):
                seen_local_nodes.add(member)
                local_nodes.append(member)

    return first_group_line, local_nodes


def _check_rules(
    config: ParsedConfig,
    defined_group_names: set[str],
    issues: list[Issue],
) -> None:
    seen_raw_rules: dict[str, int] = {}
    duplicate_rule_indices: set[int] = set()
    final_entries: list[tuple[int, int]] = []

    seen_domain_suffixes: dict[str, int] = {}
    seen_domains: dict[str, int] = {}
    seen_geoips: dict[str, int] = {}
    seen_rulesets: dict[str, int] = {}
    first_final_line: Optional[int] = None

    for idx, rule in enumerate(config.rules):
        raw_key = rule.raw.strip()
        is_duplicate = raw_key in seen_raw_rules
        if is_duplicate:
            duplicate_rule_indices.add(idx)
            issues.append(
                Issue(
                    severity="ERROR",
                    code="DUPLICATE_RULE",
                    line_no=rule.line_no,
                    message=(
                        f"Duplicate rule line (first appeared on line "
                        f"{seen_raw_rules[raw_key]})"
                    ),
                )
            )
        else:
            seen_raw_rules[raw_key] = rule.line_no

        if not rule.policy or not rule.policy.strip():
            issues.append(
                Issue(
                    severity="ERROR",
                    code="UNDEFINED_RULE_POLICY",
                    line_no=rule.line_no,
                    message=f"Rule {rule.rule_type!r} is missing a target policy",
                )
            )
        elif (
            rule.policy not in defined_group_names
            and rule.policy not in BUILTIN_POLICIES
        ):
            issues.append(
                Issue(
                    severity="ERROR",
                    code="UNDEFINED_RULE_POLICY",
                    line_no=rule.line_no,
                    message=f"Rule references undefined policy {rule.policy!r}",
                )
            )

        rule_type = rule.rule_type
        value = rule.value
        domain_valid = False
        geoip_valid = False
        ruleset_valid = False

        if rule_type == "FINAL":
            final_entries.append((idx, rule.line_no))
        elif rule_type == "RULE-SET":
            ruleset_valid = _is_valid_ruleset_url(value)
            if not ruleset_valid:
                issues.append(
                    Issue(
                        severity="ERROR",
                        code="INVALID_RULESET_URL",
                        line_no=rule.line_no,
                        message=(
                            f"Invalid RULE-SET URL {value!r}: expected http:// or "
                            f"https:// URL with a non-empty host and no whitespace"
                        ),
                    )
                )
        elif rule_type in ("DOMAIN", "DOMAIN-SUFFIX"):
            domain_valid = _is_valid_domain(value)
            if not domain_valid:
                issues.append(
                    Issue(
                        severity="ERROR",
                        code="INVALID_DOMAIN",
                        line_no=rule.line_no,
                        message=(
                            f"Invalid {rule_type} value {value!r}: domain must be "
                            f"non-empty and contain no whitespace"
                        ),
                    )
                )
        elif rule_type == "GEOIP":
            geoip_valid = _is_valid_geoip(value)
            if not geoip_valid:
                issues.append(
                    Issue(
                        severity="ERROR",
                        code="INVALID_GEOIP",
                        line_no=rule.line_no,
                        message=(
                            f"Invalid GEOIP code {value!r}: expected a 2-letter "
                            f"ASCII country code"
                        ),
                    )
                )

        # Shadowing check (skip exact duplicates already flagged as DUPLICATE_RULE).
        if idx not in duplicate_rule_indices:
            shadowing_lines: list[int] = []
            if first_final_line is not None:
                shadowing_lines.append(first_final_line)

            if rule_type == "DOMAIN" and domain_valid and value is not None:
                domain_norm = _normalize_domain(value)
                if domain_norm:
                    if domain_norm in seen_domains:
                        shadowing_lines.append(seen_domains[domain_norm])
                    for candidate in _domain_suffix_candidates(domain_norm):
                        if candidate in seen_domain_suffixes:
                            shadowing_lines.append(seen_domain_suffixes[candidate])
            elif rule_type == "DOMAIN-SUFFIX" and domain_valid and value is not None:
                domain_norm = _normalize_domain(value)
                if domain_norm:
                    for candidate in _domain_suffix_candidates(domain_norm):
                        if candidate in seen_domain_suffixes:
                            shadowing_lines.append(seen_domain_suffixes[candidate])
            elif rule_type == "GEOIP" and geoip_valid and value is not None:
                code_upper = value.upper()
                if code_upper in seen_geoips:
                    shadowing_lines.append(seen_geoips[code_upper])
            elif rule_type == "RULE-SET" and ruleset_valid and value is not None:
                if value in seen_rulesets:
                    shadowing_lines.append(seen_rulesets[value])

            if shadowing_lines:
                earliest_line = min(shadowing_lines)
                issues.append(
                    Issue(
                        severity="WARNING",
                        code="SHADOWED_RULE",
                        line_no=rule.line_no,
                        message=f"Rule is shadowed by earlier rule on line {earliest_line}",
                    )
                )

        # Register valid rules for shadowing checks on subsequent lines.
        if rule_type == "FINAL":
            if first_final_line is None:
                first_final_line = rule.line_no
        elif rule_type == "DOMAIN" and domain_valid and value is not None:
            domain_norm = _normalize_domain(value)
            if domain_norm and domain_norm not in seen_domains:
                seen_domains[domain_norm] = rule.line_no
        elif rule_type == "DOMAIN-SUFFIX" and domain_valid and value is not None:
            domain_norm = _normalize_domain(value)
            if domain_norm and domain_norm not in seen_domain_suffixes:
                seen_domain_suffixes[domain_norm] = rule.line_no
        elif rule_type == "GEOIP" and geoip_valid and value is not None:
            code_upper = value.upper()
            if code_upper not in seen_geoips:
                seen_geoips[code_upper] = rule.line_no
        elif rule_type == "RULE-SET" and ruleset_valid and value is not None:
            if value not in seen_rulesets:
                seen_rulesets[value] = rule.line_no

    # FINAL presence, uniqueness, and placement checks.
    if not final_entries:
        rule_section_line = next(
            (section.line_no for section in config.sections if section.name == "Rule"),
            max(config.total_lines, 1),
        )
        issues.append(
            Issue(
                severity="ERROR",
                code="FINAL_MISSING",
                line_no=rule_section_line,
                message="Missing FINAL fallback rule in [Rule] section",
            )
        )
    else:
        first_final_line_no = final_entries[0][1]
        for _, extra_line_no in final_entries[1:]:
            issues.append(
                Issue(
                    severity="ERROR",
                    code="FINAL_DUPLICATE",
                    line_no=extra_line_no,
                    message=(
                        f"Duplicate FINAL rule (first FINAL rule on line "
                        f"{first_final_line_no})"
                    ),
                )
            )
        last_rule_idx = len(config.rules) - 1
        for idx, final_line_no in final_entries:
            if idx != last_rule_idx:
                issues.append(
                    Issue(
                        severity="ERROR",
                        code="FINAL_NOT_LAST",
                        line_no=final_line_no,
                        message="FINAL rule must be the last rule in [Rule] section",
                    )
                )


def _check_hosts(config: ParsedConfig, issues: list[Issue]) -> None:
    for entry in config.hosts:
        if not entry.domain or not entry.domain.strip():
            issues.append(
                Issue(
                    severity="ERROR",
                    code="INVALID_HOST_VALUE",
                    line_no=entry.line_no,
                    message="Host entry is missing a domain name",
                )
            )
        elif not _is_valid_host_value(entry.value):
            issues.append(
                Issue(
                    severity="ERROR",
                    code="INVALID_HOST_VALUE",
                    line_no=entry.line_no,
                    message=(
                        f"Invalid [Host] value {entry.value!r} for {entry.domain!r}: "
                        f"expected a valid IPv4/IPv6 address or server:<target>"
                    ),
                )
            )


def _check_url_rewrites(config: ParsedConfig, issues: list[Issue]) -> None:
    for entry in config.url_rewrites:
        if len(entry.parts) != 3:
            issues.append(
                Issue(
                    severity="ERROR",
                    code="INVALID_URL_REWRITE",
                    line_no=entry.line_no,
                    message=(
                        f"URL Rewrite entry must have 3 whitespace-separated parts, "
                        f"found {len(entry.parts)}"
                    ),
                )
            )
            continue

        pattern, _, status_code = entry.parts
        try:
            re.compile(pattern)
        except re.error as exc:
            issues.append(
                Issue(
                    severity="ERROR",
                    code="INVALID_URL_REWRITE",
                    line_no=entry.line_no,
                    message=f"Invalid URL Rewrite regex {pattern!r}: {exc}",
                )
            )

        if _ASCII_DIGITS_RE.fullmatch(status_code) is None:
            issues.append(
                Issue(
                    severity="ERROR",
                    code="INVALID_URL_REWRITE",
                    line_no=entry.line_no,
                    message=(
                        f"Invalid URL Rewrite status code {status_code!r}: "
                        f"expected ASCII digits"
                    ),
                )
            )


def _check_unused_groups(
    config: ParsedConfig,
    first_group_line: dict[str, int],
    issues: list[Issue],
) -> None:
    defined_group_names = set(first_group_line)
    referenced_groups: set[str] = set()

    for rule in config.rules:
        if rule.policy and rule.policy in defined_group_names:
            referenced_groups.add(rule.policy)

    for group in config.proxy_groups:
        for member in group.members:
            if member != group.name and member in defined_group_names:
                referenced_groups.add(member)

    for group_name, first_line in first_group_line.items():
        if group_name not in referenced_groups:
            issues.append(
                Issue(
                    severity="WARNING",
                    code="UNUSED_GROUP",
                    line_no=first_line,
                    message=(
                        f"Proxy group {group_name!r} is never referenced by any "
                        f"rule or other proxy group"
                    ),
                )
            )


def validate_config(config: ParsedConfig) -> ValidationResult:
    """Validate a parsed Shadowrocket configuration and return all issues."""
    issues: list[Issue] = []

    for line_no, msg in config.parse_errors:
        issues.append(
            Issue(
                severity="ERROR",
                code="PARSE_ERROR",
                line_no=line_no,
                message=msg,
            )
        )

    _check_sections(config, issues)
    first_group_line, local_nodes = _check_proxy_groups(config, issues)
    defined_group_names = set(first_group_line)
    _check_rules(config, defined_group_names, issues)
    _check_hosts(config, issues)
    _check_url_rewrites(config, issues)
    _check_unused_groups(config, first_group_line, issues)

    issues.sort(
        key=lambda issue: (
            issue.line_no,
            0 if issue.severity == "ERROR" else 1,
            issue.code,
            issue.message,
        )
    )
    return ValidationResult(issues=issues, local_nodes=local_nodes)
