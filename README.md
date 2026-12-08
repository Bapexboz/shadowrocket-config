# shadowrocket-config

Personal Shadowrocket configuration files and an offline static validator for checking rule, proxy group, host, and rewrite integrity before syncing.

## Repository Overview

- `Shadowrocket.conf` — Primary Shadowrocket configuration (`[General]`, `[Proxy Group]`, `[Rule]`, `[Host]`, `[URL Rewrite]`, `[MITM]`). Local proxy nodes are referenced by name only; no credentials (UUIDs, keys, or server addresses) are stored in this repository.
- `Whitelist.conf` — Whitelist-based fallback Shadowrocket configuration.
- `validate.py` & `validator/` — Offline configuration validator for Shadowrocket `.conf` files.
- `tests/` — `pytest` test suite for the validator.

## Configuration Validator (`validate.py`)

`validate.py` statically checks a Shadowrocket `.conf` file for structural, syntax, and semantic issues.

- **Runtime requirements**: Python 3 using the standard library only (zero third-party runtime dependencies).
- **Fully offline**: Never performs network requests and never fetches `RULE-SET` URLs.

### CLI Usage

```bash
# Validate ./Shadowrocket.conf (default)
python3 validate.py

# Validate a specific configuration file
python3 validate.py path/to/config.conf
```

### Exit Codes

| Exit Code | Meaning |
| --- | --- |
| `0` | No errors found (warnings may still be reported) |
| `1` | One or more validation errors found |
| `2` | File not found / unreadable, or CLI usage error |

### Report Format

Output is grouped into `ERROR`, `WARNING`, and `LOCAL NODES` sections, with 1-based line numbers (`Line <N>`) for every diagnostic:

```text
Validation report: Shadowrocket.conf

ERROR (0):
  (none)

WARNING (0):
  (none)

LOCAL NODES (4):
  - TmhHost LA Hysteria2
  - TmhHost LA REALITY
  - V.PS Tokyo Hysteria2
  - V.PS Tokyo REALITY

Summary: 0 error(s), 0 warning(s), 4 local node(s)
```

`LOCAL NODES` lists proxy group members that are neither built-in policies nor defined proxy groups (for example, `TmhHost LA Hysteria2`, `TmhHost LA REALITY`, `V.PS Tokyo Hysteria2`, and `V.PS Tokyo REALITY`). These represent local-only Shadowrocket nodes kept on-device so credentials stay out of the repository, and they are treated as valid group members rather than errors or warnings.

### What Is Checked

#### Errors (exit code `1`)

- **Undefined rule policies**: Every rule policy in `[Rule]` must reference a defined `[Proxy Group]` or a built-in policy (`DIRECT`, `PROXY`, `REJECT`).
- **Invalid `policy-select-name`**: A group's `policy-select-name` must be one of that group's declared members.
- **Duplicate proxy group names**: Proxy group names in `[Proxy Group]` must be unique.
- **Duplicate rule lines**: Exact duplicate lines in `[Rule]` are rejected.
- **`FINAL` rule checks**: `[Rule]` must contain exactly one `FINAL` rule, and it must be the last rule.
- **Invalid `RULE-SET` URLs**: `RULE-SET` values must begin with `http://` or `https://` and contain no whitespace.
- **Invalid `DOMAIN` / `DOMAIN-SUFFIX` values**: Domain values cannot be empty or contain whitespace.
- **Invalid `GEOIP` codes**: `GEOIP` values must be 2-letter ASCII country codes (e.g. `CN`).
- **Invalid `[Host]` values**: Host mappings must use a valid IPv4/IPv6 address or a `server:...` directive (e.g. `server:system`).
- **Invalid `[URL Rewrite]` lines**: Each entry must have exactly 3 whitespace-separated tokens, a valid regular expression in the first token, and a numeric status code in the third token.
- **Parse errors**: Malformed key/value entries or non-comment content appearing before any section header.

#### Warnings (exit code `0`)

- **Shadowed rules**: A later rule masked by an earlier broader or identical rule under Shadowrocket's first-match semantics (for example, `DOMAIN-SUFFIX,example.com,...` appearing before `DOMAIN,sub.example.com,...`).
- **Unused proxy groups**: A defined proxy group not referenced by any `[Rule]` or by any other `[Proxy Group]`.
- **Unknown section names**: Section headers outside `[General]`, `[Proxy Group]`, `[Rule]`, `[Host]`, `[URL Rewrite]`, and `[MITM]`.

> **Note:** Mutual references between proxy groups (where Group A lists Group B and Group B lists Group A) are intentional and allowed—they are neither errors nor warnings.

## Running Tests

If `pytest` is already installed globally:

```bash
pytest
```

Otherwise, install `pytest` into a local virtual environment and run the test suite:

```bash
python3 -m venv .venv
.venv/bin/pip install pytest
.venv/bin/pytest
```
