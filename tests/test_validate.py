"""Comprehensive pytest test suite for the Shadowrocket configuration validator."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import validate
from validator.checks import Issue, ValidationResult, validate_config
from validator.parser import parse_file, parse_text

VALIDATE_SCRIPT = REPO_ROOT / "validate.py"
SHADOWROCKET_CONF = REPO_ROOT / "Shadowrocket.conf"


def write_conf(tmp_path: Path, lines: list[str], name: str = "test.conf") -> Path:
    """Write a temporary Shadowrocket config file from 1-based line items."""
    conf_path = tmp_path / name
    conf_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return conf_path


def run_check(tmp_path: Path, lines: list[str], name: str = "test.conf") -> ValidationResult:
    """Write lines to a temp config, parse via parse_file, and validate."""
    conf_path = write_conf(tmp_path, lines, name=name)
    parsed = parse_file(conf_path)
    return validate_config(parsed)


def find_issues(
    result: ValidationResult,
    *,
    severity: str,
    code: str,
) -> list[Issue]:
    """Return issues matching both severity and code."""
    return [
        issue
        for issue in result.issues
        if issue.severity == severity and issue.code == code
    ]


# ---------------------------------------------------------------------------
# 1. Synthetic ERROR checks
# ---------------------------------------------------------------------------


class TestErrorChecks:
    """Synthetic tests for every ERROR check with exact severity and line_no."""

    def test_parse_error_in_section(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[General]",
                "malformed_entry_without_equals",
                "[Rule]",
                "FINAL,DIRECT",
            ],
        )
        matches = find_issues(result, severity="ERROR", code="PARSE_ERROR")
        assert len(matches) == 1
        assert matches[0].severity == "ERROR"
        assert matches[0].line_no == 2
        assert result.has_errors

    def test_parse_error_before_any_section(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "orphan-key = value",
                "[Rule]",
                "FINAL,DIRECT",
            ],
        )
        matches = find_issues(result, severity="ERROR", code="PARSE_ERROR")
        assert len(matches) == 1
        assert matches[0].severity == "ERROR"
        assert matches[0].line_no == 1

    def test_undefined_rule_policy(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Proxy Group]",
                "Main = select,DIRECT,PROXY",
                "[Rule]",
                "DOMAIN,example.com,NoSuchPolicy",
                "FINAL,Main",
            ],
        )
        assert len(result.errors) == 1
        err = result.errors[0]
        assert err.severity == "ERROR"
        assert err.code == "UNDEFINED_RULE_POLICY"
        assert err.line_no == 4

    def test_local_node_used_directly_in_rule_is_error(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Proxy Group]",
                "Nodes = select,TmhHost LA Hysteria2,DIRECT",
                "[Rule]",
                "DOMAIN,example.com,TmhHost LA Hysteria2",
                "FINAL,Nodes",
            ],
        )
        assert "TmhHost LA Hysteria2" in result.local_nodes
        assert len(result.errors) == 1
        err = result.errors[0]
        assert err.severity == "ERROR"
        assert err.code == "UNDEFINED_RULE_POLICY"
        assert err.line_no == 4

    def test_missing_rule_policy_is_undefined_policy_error(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN,example.com",
                "FINAL,DIRECT",
            ],
        )
        matches = find_issues(result, severity="ERROR", code="UNDEFINED_RULE_POLICY")
        assert len(matches) == 1
        assert matches[0].line_no == 2

    def test_builtin_rule_policies_are_valid(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN,a.example.com,DIRECT",
                "DOMAIN,b.example.com,PROXY",
                "DOMAIN,c.example.com,REJECT",
                "FINAL,DIRECT",
            ],
        )
        assert not result.errors
        assert not result.warnings

    def test_invalid_policy_select_name(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Proxy Group]",
                "Main = select,DIRECT,PROXY,policy-select-name=REJECT",
                "[Rule]",
                "FINAL,Main",
            ],
        )
        assert len(result.errors) == 1
        err = result.errors[0]
        assert err.severity == "ERROR"
        assert err.code == "INVALID_POLICY_SELECT_NAME"
        assert err.line_no == 2

    def test_valid_policy_select_name_passes(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Proxy Group]",
                "Main = select,TmhHost LA Hysteria2,DIRECT,PROXY,policy-select-name=TmhHost LA Hysteria2",
                "[Rule]",
                "FINAL,Main",
            ],
        )
        assert not result.errors
        assert not result.warnings

    def test_duplicate_proxy_group(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Proxy Group]",
                "Main = select,DIRECT,PROXY",
                "Backup = select,DIRECT,PROXY",
                "Main = select,PROXY,DIRECT",
                "[Rule]",
                "DOMAIN,example.com,Backup",
                "FINAL,Main",
            ],
        )
        assert len(result.errors) == 1
        err = result.errors[0]
        assert err.severity == "ERROR"
        assert err.code == "DUPLICATE_GROUP"
        assert err.line_no == 4

    def test_duplicate_rule_line(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN-SUFFIX,example.com,DIRECT",
                "DOMAIN,other.org,PROXY",
                "DOMAIN-SUFFIX,example.com,DIRECT",
                "FINAL,DIRECT",
            ],
        )
        assert len(result.errors) == 1
        err = result.errors[0]
        assert err.severity == "ERROR"
        assert err.code == "DUPLICATE_RULE"
        assert err.line_no == 4
        # Exact duplicates should not also trigger a redundant SHADOWED_RULE warning.
        assert not find_issues(result, severity="WARNING", code="SHADOWED_RULE")

    def test_final_missing_with_rule_section(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[General]",
                "ipv6 = false",
                "[Rule]",
                "DOMAIN,example.com,DIRECT",
            ],
        )
        assert len(result.errors) == 1
        err = result.errors[0]
        assert err.severity == "ERROR"
        assert err.code == "FINAL_MISSING"
        assert err.line_no == 3

    def test_final_missing_without_rule_section(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[General]",
                "ipv6 = false",
            ],
        )
        assert len(result.errors) == 1
        err = result.errors[0]
        assert err.severity == "ERROR"
        assert err.code == "FINAL_MISSING"
        assert err.line_no == 2

    def test_final_duplicated(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN,example.com,DIRECT",
                "FINAL,DIRECT",
                "FINAL,PROXY",
            ],
        )
        dup_errors = find_issues(result, severity="ERROR", code="FINAL_DUPLICATE")
        assert len(dup_errors) == 1
        assert dup_errors[0].severity == "ERROR"
        assert dup_errors[0].line_no == 4

    def test_final_not_last(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN,first.example.com,DIRECT",
                "FINAL,DIRECT",
                "DOMAIN,after.example.com,PROXY",
            ],
        )
        not_last_errors = find_issues(result, severity="ERROR", code="FINAL_NOT_LAST")
        assert len(not_last_errors) == 1
        assert not_last_errors[0].severity == "ERROR"
        assert not_last_errors[0].line_no == 3

    @pytest.mark.parametrize(
        "bad_url",
        [
            "ftp://example.com/rules.list",
            "example.com/rules.list",
            "/local/path/rules.list",
            "http://",
            "https://",
            "",
            "https://example.com/my rules.list",
        ],
    )
    def test_invalid_ruleset_url(self, tmp_path: Path, bad_url: str) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                f"RULE-SET,{bad_url},DIRECT",
                "FINAL,DIRECT",
            ],
        )
        matches = find_issues(result, severity="ERROR", code="INVALID_RULESET_URL")
        assert len(matches) == 1
        assert matches[0].severity == "ERROR"
        assert matches[0].line_no == 2

    @pytest.mark.parametrize(
        "good_url",
        [
            "http://example.com/rules.list",
            "https://raw.githubusercontent.com/org/repo/main/rules.list",
        ],
    )
    def test_valid_ruleset_url_passes(self, tmp_path: Path, good_url: str) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                f"RULE-SET,{good_url},DIRECT",
                "FINAL,DIRECT",
            ],
        )
        assert not result.errors
        assert not result.warnings

    @pytest.mark.parametrize(
        "rule_line",
        [
            "DOMAIN,,DIRECT",
            "DOMAIN,exa mple.com,DIRECT",
            "DOMAIN, example.com,DIRECT",
            "DOMAIN-SUFFIX,,DIRECT",
            "DOMAIN-SUFFIX,exa mple.com,DIRECT",
            "DOMAIN-SUFFIX,example.com ,DIRECT",
        ],
    )
    def test_invalid_domain_and_domain_suffix(
        self, tmp_path: Path, rule_line: str
    ) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN,ok.example.com,DIRECT",
                rule_line,
                "FINAL,DIRECT",
            ],
        )
        matches = find_issues(result, severity="ERROR", code="INVALID_DOMAIN")
        assert len(matches) == 1
        assert matches[0].severity == "ERROR"
        assert matches[0].line_no == 3

    @pytest.mark.parametrize("bad_code", ["CHN", "C", "12", "", "C1", " CN", "CN "])
    def test_invalid_geoip(self, tmp_path: Path, bad_code: str) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                f"GEOIP,{bad_code},DIRECT",
                "FINAL,DIRECT",
            ],
        )
        matches = find_issues(result, severity="ERROR", code="INVALID_GEOIP")
        assert len(matches) == 1
        assert matches[0].severity == "ERROR"
        assert matches[0].line_no == 2

    @pytest.mark.parametrize("good_code", ["CN", "US", "jp"])
    def test_valid_geoip_passes(self, tmp_path: Path, good_code: str) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                f"GEOIP,{good_code},DIRECT",
                "FINAL,DIRECT",
            ],
        )
        assert not result.errors
        assert not result.warnings

    @pytest.mark.parametrize(
        "host_line",
        [
            "bad.example.com = not-an-ip",
            "bad.example.com = 999.999.999.999",
            "bad.example.com = server:",
            "bad.example.com = server:system extra",
            "bad.example.com =",
            "bad.example.com",
        ],
    )
    def test_invalid_host_value(self, tmp_path: Path, host_line: str) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "FINAL,DIRECT",
                "[Host]",
                "localhost = 127.0.0.1",
                host_line,
            ],
        )
        matches = find_issues(result, severity="ERROR", code="INVALID_HOST_VALUE")
        assert len(matches) == 1
        assert matches[0].severity == "ERROR"
        assert matches[0].line_no == 5

    def test_valid_host_values_pass(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "FINAL,DIRECT",
                "[Host]",
                "localhost = 127.0.0.1",
                "ipv6-loopback.local = ::1",
                "ipv6-full.local = 2001:db8::1",
                "office.example.com = server:system",
                "corp.example.com = server:8.8.8.8",
            ],
        )
        assert not result.errors
        assert not result.warnings

    @pytest.mark.parametrize(
        "rewrite_line",
        [
            "^https?://g.cn https://www.google.com",
            "^https?://g.cn https://www.google.com 302 extra",
            "[unclosed https://www.google.com 302",
            "^https?://g.cn https://www.google.com redirect",
            "^https?://g.cn https://www.google.com 302a",
        ],
    )
    def test_invalid_url_rewrite(self, tmp_path: Path, rewrite_line: str) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "FINAL,DIRECT",
                "[URL Rewrite]",
                "^https?://(www.)?g.cn https://www.google.com 302",
                rewrite_line,
            ],
        )
        matches = find_issues(result, severity="ERROR", code="INVALID_URL_REWRITE")
        assert len(matches) == 1
        assert matches[0].severity == "ERROR"
        assert matches[0].line_no == 5

    def test_valid_url_rewrite_passes(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "FINAL,DIRECT",
                "[URL Rewrite]",
                "^https?://(www.)?g.cn https://www.google.com 302",
                "^https?://(www.)?google.cn https://www.google.com 301",
            ],
        )
        assert not result.errors
        assert not result.warnings


# ---------------------------------------------------------------------------
# 2. Synthetic WARNING checks
# ---------------------------------------------------------------------------


class TestWarningChecks:
    """Synthetic tests for every WARNING check with exact severity and line_no."""

    def test_shadowed_domain_by_domain_suffix(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN-SUFFIX,example.com,DIRECT",
                "DOMAIN,sub.example.com,PROXY",
                "FINAL,DIRECT",
            ],
        )
        assert not result.errors
        matches = find_issues(result, severity="WARNING", code="SHADOWED_RULE")
        assert len(matches) == 1
        assert matches[0].severity == "WARNING"
        assert matches[0].line_no == 3

    def test_shadowed_domain_suffix_by_broader_domain_suffix(
        self, tmp_path: Path
    ) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN-SUFFIX,example.com,DIRECT",
                "DOMAIN-SUFFIX,sub.example.com,PROXY",
                "FINAL,DIRECT",
            ],
        )
        assert not result.errors
        matches = find_issues(result, severity="WARNING", code="SHADOWED_RULE")
        assert len(matches) == 1
        assert matches[0].severity == "WARNING"
        assert matches[0].line_no == 3

    def test_shadowed_exact_domain_with_different_policy(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN,a.example.com,DIRECT",
                "DOMAIN,a.example.com,PROXY",
                "FINAL,DIRECT",
            ],
        )
        assert not result.errors
        matches = find_issues(result, severity="WARNING", code="SHADOWED_RULE")
        assert len(matches) == 1
        assert matches[0].severity == "WARNING"
        assert matches[0].line_no == 3

    def test_non_shadowed_rule_ordering_has_zero_warnings(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN,sub.example.com,PROXY",
                "DOMAIN-SUFFIX,example.com,DIRECT",
                "DOMAIN-SUFFIX,wetype.weixin.qq.com,PROXY",
                "DOMAIN-SUFFIX,wetype995.weixin.qq.com,PROXY",
                "FINAL,DIRECT",
            ],
        )
        assert not result.errors
        assert not result.warnings

    def test_unused_proxy_group(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[Proxy Group]",
                "UsedGroup = select,DIRECT,PROXY",
                "UnusedGroup = select,DIRECT,PROXY",
                "[Rule]",
                "FINAL,UsedGroup",
            ],
        )
        assert not result.errors
        matches = find_issues(result, severity="WARNING", code="UNUSED_GROUP")
        assert len(matches) == 1
        assert matches[0].severity == "WARNING"
        assert matches[0].line_no == 3

    def test_unknown_section(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "[General]",
                "ipv6 = false",
                "[Custom Future Section]",
                "anything can go here without causing parse errors",
                "[Rule]",
                "FINAL,DIRECT",
            ],
        )
        assert not result.errors
        matches = find_issues(result, severity="WARNING", code="UNKNOWN_SECTION")
        assert len(matches) == 1
        assert matches[0].severity == "WARNING"
        assert matches[0].line_no == 3


# ---------------------------------------------------------------------------
# 3. Behavioral / non-false-positive tests
# ---------------------------------------------------------------------------


class TestBehavioralNonFalsePositives:
    """Verify intentional Shadowrocket patterns do not cause false positives."""

    def test_local_nodes_reported_cleanly_without_issues(self, tmp_path: Path) -> None:
        conf_path = write_conf(
            tmp_path,
            [
                "[Proxy Group]",
                "US = select,TmhHost LA Hysteria2,TmhHost LA REALITY,DIRECT,policy-select-name=TmhHost LA Hysteria2",
                "JP = select,V.PS Tokyo Hysteria2,TmhHost LA Hysteria2,PROXY",
                "[Rule]",
                "DOMAIN,us.example.com,US",
                "FINAL,JP",
            ],
        )
        result = validate_config(parse_file(conf_path))
        assert not result.errors
        assert not result.warnings
        assert result.local_nodes == [
            "TmhHost LA Hysteria2",
            "TmhHost LA REALITY",
            "V.PS Tokyo Hysteria2",
        ]

        report = validate.format_report(result, conf_path)
        assert "LOCAL NODES" in report
        for node in result.local_nodes:
            assert node in report

    def test_mutual_references_between_proxy_groups_allowed(
        self, tmp_path: Path
    ) -> None:
        result = run_check(
            tmp_path,
            [
                "[Proxy Group]",
                "GroupA = select,GroupB,DIRECT,policy-select-name=GroupB",
                "GroupB = select,GroupA,PROXY,policy-select-name=GroupA",
                "[Rule]",
                "FINAL,GroupA",
            ],
        )
        assert not result.errors
        assert not result.warnings

    def test_general_values_containing_commas_preserved(self) -> None:
        text = "\n".join(
            [
                "[General]",
                "skip-proxy = a,b,c",
                "tun-excluded-routes = 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8",
                "[Rule]",
                "FINAL,DIRECT",
            ]
        )
        parsed = parse_text(text)
        general_map = {entry.key: entry.value for entry in parsed.general}
        assert general_map["skip-proxy"] == "a,b,c"
        assert (
            general_map["tun-excluded-routes"]
            == "10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8"
        )
        result = validate_config(parsed)
        assert not result.errors
        assert not result.warnings

    def test_utf8_emoji_group_names_and_hash_comments(self, tmp_path: Path) -> None:
        result = run_check(
            tmp_path,
            [
                "# Top-level comment with emoji 🚀 and 中文",
                "[General]",
                "  # Indented comment",
                "ipv6 = false",
                "[Proxy Group]",
                "# Emoji groups with local node",
                "🚀 节点选择 = select,🏠 住宅IP,DIRECT,PROXY,policy-select-name=🏠 住宅IP",
                "🏠 住宅IP = select,TmhHost LA Hysteria2,🚀 节点选择,DIRECT",
                "🐟 漏网之鱼 = select,🚀 节点选择,DIRECT,policy-select-name=🚀 节点选择",
                "[Rule]",
                "# DOMAIN,invalid domain,MissingGroup",
                "DOMAIN-SUFFIX,example.com,🚀 节点选择",
                "FINAL,🐟 漏网之鱼",
            ],
        )
        assert not result.errors
        assert not result.warnings
        assert result.local_nodes == ["TmhHost LA Hysteria2"]


# ---------------------------------------------------------------------------
# 4. CLI & exit code tests
# ---------------------------------------------------------------------------


class TestCliAndExitCodes:
    """Test validate.py CLI behavior, report output, and exit codes 0 / 1 / 2."""

    def test_cli_clean_config_exits_0(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        conf_path = write_conf(
            tmp_path,
            [
                "[Proxy Group]",
                "Main = select,DIRECT,PROXY",
                "[Rule]",
                "DOMAIN,example.com,Main",
                "FINAL,Main",
            ],
        )
        exit_code = validate.main([str(conf_path)])
        captured = capsys.readouterr()
        assert exit_code == 0
        assert "ERROR" in captured.out
        assert "WARNING" in captured.out

        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT), str(conf_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0
        assert "LOCAL NODES" in proc.stdout

    def test_cli_warning_only_config_exits_0_and_reports_warning(
        self, tmp_path: Path
    ) -> None:
        conf_path = write_conf(
            tmp_path,
            [
                "[Proxy Group]",
                "Used = select,DIRECT,PROXY",
                "Unused = select,DIRECT,PROXY",
                "[Rule]",
                "FINAL,Used",
            ],
        )
        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT), str(conf_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0
        assert "WARNING" in proc.stdout
        assert "Line 3:" in proc.stdout
        assert "UNUSED_GROUP" in proc.stdout

    def test_cli_error_config_exits_1_and_reports_error(self, tmp_path: Path) -> None:
        conf_path = write_conf(
            tmp_path,
            [
                "[Rule]",
                "DOMAIN,example.com,MissingGroup",
                "FINAL,DIRECT",
            ],
        )
        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT), str(conf_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 1
        assert "ERROR" in proc.stdout
        assert "Line 2:" in proc.stdout
        assert "UNDEFINED_RULE_POLICY" in proc.stdout

    def test_cli_missing_file_exits_2(self, tmp_path: Path) -> None:
        missing = tmp_path / "does_not_exist.conf"
        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT), str(missing)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 2
        assert proc.stderr.strip() != ""

    def test_cli_unknown_flag_exits_2(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT), "--unknown-flag"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 2

    def test_cli_too_many_args_exits_2(self, tmp_path: Path) -> None:
        a = write_conf(tmp_path, ["[Rule]", "FINAL,DIRECT"], name="a.conf")
        b = write_conf(tmp_path, ["[Rule]", "FINAL,DIRECT"], name="b.conf")
        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT), str(a), str(b)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 2

    def test_cli_default_path_validates_shadowrocket_conf(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0
        assert "Shadowrocket.conf" in proc.stdout
        assert "LOCAL NODES" in proc.stdout


# ---------------------------------------------------------------------------
# 5. Golden test on real Shadowrocket.conf
# ---------------------------------------------------------------------------


class TestGoldenShadowrocketConfig:
    """Validate the real repository Shadowrocket.conf end-to-end."""

    def test_real_shadowrocket_conf_has_zero_errors_and_lists_local_nodes(
        self,
    ) -> None:
        assert SHADOWROCKET_CONF.is_file(), f"Missing {SHADOWROCKET_CONF}"
        parsed = parse_file(SHADOWROCKET_CONF)
        result = validate_config(parsed)

        if result.warnings:
            for warning in result.warnings:
                print(
                    f"WARNING Line {warning.line_no}: "
                    f"[{warning.code}] {warning.message}"
                )

        assert not result.errors, (
            "Expected 0 errors in Shadowrocket.conf, got:\n"
            + "\n".join(
                f"  Line {e.line_no}: [{e.code}] {e.message}" for e in result.errors
            )
        )
        assert not result.has_errors

        expected_local_nodes = [
            "TmhHost LA Hysteria2",
            "TmhHost LA REALITY",
            "V.PS Tokyo Hysteria2",
            "V.PS Tokyo REALITY",
        ]
        for node in expected_local_nodes:
            assert node in result.local_nodes

        for issue in result.issues:
            for node in expected_local_nodes:
                assert node not in issue.message

        report = validate.format_report(result, SHADOWROCKET_CONF)
        assert "LOCAL NODES" in report
        for node in expected_local_nodes:
            assert node in report
