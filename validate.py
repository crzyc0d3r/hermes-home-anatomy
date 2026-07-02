"""Validate the layout and invariants of a Hermes-style agent home folder.

Checks structure, parses config and cron definitions, enforces the tier-1
memory character budgets, verifies every skill has a SKILL.md, probes the
tier-2 SQLite memory database, and flags anything in secrets.json that does
not look like a placeholder.

Exit code 0 = healthy (warnings allowed), 1 = errors found.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

REQUIRED_PATHS = [
    "config.json",
    "credentials/secrets.json",
    "identity/SOUL.md",
    "memory/facts.md",
    "memory/profile.md",
    "skills",
    "sessions",
    "cron/jobs.json",
    "logs",
]

REQUIRED_CONFIG_KEYS = ["model", "terminal_backend", "tools", "mcp_servers"]

DEFAULT_BUDGETS = {"facts_char_budget": 2200, "profile_char_budget": 1375}

PLACEHOLDER_MARKERS = ("YOUR_", "PLACEHOLDER", "CHANGEME", "<", "xxx", "...")


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.ok: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def passed(self, msg: str) -> None:
        self.ok.append(msg)

    def dump(self) -> int:
        for msg in self.ok:
            print(f"  OK    {msg}")
        for msg in self.warnings:
            print(f"  WARN  {msg}")
        for msg in self.errors:
            print(f"  ERROR {msg}")
        print(f"\n{len(self.ok)} ok, {len(self.warnings)} warnings, "
              f"{len(self.errors)} errors")
        return 1 if self.errors else 0


def check_structure(home: Path, rep: Report) -> None:
    for rel in REQUIRED_PATHS:
        if (home / rel).exists():
            rep.passed(f"{rel} exists")
        else:
            rep.error(f"missing required path: {rel}")


def check_config(home: Path, rep: Report) -> dict:
    path = home / "config.json"
    if not path.exists():
        return {}
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        rep.error(f"config.json is not valid JSON: {exc}")
        return {}
    for key in REQUIRED_CONFIG_KEYS:
        if key in config:
            rep.passed(f"config.json has '{key}'")
        else:
            rep.error(f"config.json missing key '{key}'")
    return config


def check_identity(home: Path, rep: Report) -> None:
    path = home / "identity" / "SOUL.md"
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        rep.error("SOUL.md is empty — the agent has no identity anchor")
    elif len(text) > 4000:
        rep.warn(f"SOUL.md is {len(text)} chars; identity blocks should "
                 f"stay lean (every byte costs latency and tokens)")
    else:
        rep.passed(f"SOUL.md present ({len(text)} chars)")


def check_memory(home: Path, rep: Report, config: dict) -> None:
    budgets = dict(DEFAULT_BUDGETS)
    budgets.update(config.get("memory", {}))
    for fname, key in (("facts.md", "facts_char_budget"),
                       ("profile.md", "profile_char_budget")):
        path = home / "memory" / fname
        if not path.exists():
            continue
        n = len(path.read_text(encoding="utf-8"))
        budget = int(budgets[key])
        if n > budget:
            rep.warn(f"memory/{fname} is {n} chars (budget {budget}); "
                     f"time to consolidate: merge entries, drop redundancy")
        else:
            rep.passed(f"memory/{fname} within budget ({n}/{budget} chars)")

    db = home / "memory" / "memory.db"
    if not db.exists():
        rep.warn("memory/memory.db missing — no tier-2 searchable memory")
        return
    try:
        conn = sqlite3.connect(db)
        try:
            count = conn.execute("SELECT count(*) FROM memories").fetchone()[0]
            fts = conn.execute(
                "SELECT count(*) FROM sqlite_master "
                "WHERE type='table' AND sql LIKE '%fts5%'"
            ).fetchone()[0]
            kind = "FTS5" if fts else "plain"
            rep.passed(f"memory.db readable ({count} rows, {kind} index)")
        finally:
            conn.close()
    except sqlite3.Error as exc:
        rep.error(f"memory.db unreadable: {exc}")


def check_skills(home: Path, rep: Report) -> None:
    skills_dir = home / "skills"
    if not skills_dir.is_dir():
        return
    skills = [d for d in skills_dir.iterdir() if d.is_dir()]
    if not skills:
        rep.warn("skills/ is empty — the agent has no learned abilities")
    for skill in skills:
        if (skill / "SKILL.md").exists():
            rep.passed(f"skill '{skill.name}' has SKILL.md")
        else:
            rep.error(f"skill '{skill.name}' is missing SKILL.md")


def check_cron(home: Path, rep: Report) -> None:
    path = home / "cron" / "jobs.json"
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        rep.error(f"cron/jobs.json is not valid JSON: {exc}")
        return
    jobs = data.get("jobs", [])
    for job in jobs:
        missing = [k for k in ("name", "cron", "prompt") if k not in job]
        if missing:
            rep.error(f"cron job {job.get('name', '?')!r} missing "
                      f"fields: {missing}")
        else:
            rep.passed(f"cron job '{job['name']}' well-formed "
                       f"({job['cron']})")


def check_secrets(home: Path, rep: Report) -> None:
    path = home / "credentials" / "secrets.json"
    if not path.exists():
        return
    try:
        secrets = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        rep.error(f"secrets.json is not valid JSON: {exc}")
        return
    for key, value in secrets.items():
        if key.startswith("_") or not isinstance(value, str):
            continue
        upper = value.upper()
        if any(marker in upper for marker in PLACEHOLDER_MARKERS):
            rep.passed(f"secret '{key}' looks like a placeholder")
        else:
            rep.warn(f"secret '{key}' does NOT look like a placeholder — "
                     f"never commit real credentials")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", default="hermes-home",
                        help="agent home directory to validate")
    args = parser.parse_args()
    home = Path(args.home)

    print(f"Validating agent home: {home}\n")
    rep = Report()
    if not home.is_dir():
        rep.error(f"{home} does not exist — run scaffold.py first")
        sys.exit(rep.dump())

    check_structure(home, rep)
    config = check_config(home, rep)
    check_identity(home, rep)
    check_memory(home, rep, config)
    check_skills(home, rep)
    check_cron(home, rep)
    check_secrets(home, rep)
    sys.exit(rep.dump())


if __name__ == "__main__":
    main()
