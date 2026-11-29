"""DEP-06 / CLAUDE.md §3: every variable the code reads is in the README table, .env.example
and compose.yaml (with a ${VAR:-default}), and nothing is documented that nothing reads."""

import re
from pathlib import Path

from app.config import Settings

REPO = Path("/repo")
# Read outside Settings: Postgres, asyncpg's TLS support, host ports and the web server.
NOT_SETTINGS = {
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
    "PGSSLROOTCERT",
    "WEB_PORT",
    "API_PORT",
    "API_INTERNAL_URL",
}


def readme_vars() -> set[str]:
    text = (REPO / "README.md").read_text()
    table = text.split("## Environment variables", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in table.splitlines() if line.startswith("| `")]
    return {v for row in rows for v in re.findall(r"`([A-Z][A-Z0-9_]+)`", row.split("|")[1])}


def env_example_vars() -> set[str]:
    lines = (REPO / ".env.example").read_text().splitlines()
    return {m.group(1) for line in lines if (m := re.match(r"#?\s*([A-Z][A-Z0-9_]+)=", line))}


def compose_vars() -> set[str]:
    return set(re.findall(r"\$\{([A-Z][A-Z0-9_]+):-", (REPO / "compose.yaml").read_text()))


def settings_vars() -> set[str]:
    return {name.upper() for name in Settings.model_fields}


def test_code_and_docs_agree() -> None:
    code = settings_vars() | NOT_SETTINGS
    assert readme_vars() == code
    assert env_example_vars() == code
    assert code <= compose_vars()
