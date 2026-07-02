"""Generate an annotated, example ``~/.hermes``-style agent home directory.

Everything a Hermes-style personal agent knows, remembers, and can do lives
in one folder.  This script materializes a documented example of that
layout in a *local* directory (never your real home dir) so you can study
each piece, then validate it with ``validate.py``.

Layout produced:

    <dest>/
      config.json               # non-secret source of truth
      credentials/
        secrets.json            # API keys / bot tokens (placeholders only!)
        oauth/                  # OAuth token cache
      identity/
        SOUL.md                 # who the agent is; slot #1 of system prompt
      memory/
        facts.md                # tier-1: conventions & lessons (~2,200 chars max)
        profile.md              # tier-1: user profile (~1,375 chars max)
        memory.db               # tier-2: SQLite + FTS5 full-text search
      skills/
        summarize-inbox/
          SKILL.md              # the procedure
          references/           # docs the agent reads
          scripts/              # executable helpers
      sessions/                 # per-platform session metadata
      cron/
        jobs.json               # scheduled jobs (described in plain English)
        runs/                   # job outputs
      extensions/               # user customization surface
      logs/                     # observability / debugging
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

CONFIG = {
    "model": "hermes-4-405b",
    "fallback_model": "hermes-4-70b",
    "terminal_backend": "pty",
    "tools": {
        "shell": True,
        "browser": True,
        "file_edit": True,
    },
    "mcp_servers": {
        "example-search": {
            "command": "uvx",
            "args": ["example-search-mcp"],
        }
    },
    "memory": {
        "facts_char_budget": 2200,
        "profile_char_budget": 1375,
    },
    "cron_tick_seconds": 60,
}

SECRETS = {
    "_comment": "Placeholders only. Real values belong in a secret manager "
                "or env vars, never in version control.",
    "OPENAI_API_KEY": "YOUR_OPENAI_API_KEY",
    "TELEGRAM_BOT_TOKEN": "YOUR_TELEGRAM_BOT_TOKEN",
}

SOUL_MD = """\
# SOUL

You are a pragmatic personal agent. This file occupies slot #1 in the
system prompt — before tools, memory snapshots, or skills load — so it
anchors identity across every session.

## Personality
Direct, curious, allergic to filler words.

## Tone
Plain language. Short sentences. No emoji.

## Hard limits
- Never send messages on the user's behalf without confirmation.
- Never store secrets in memory files.
- Ask before destructive shell commands.
"""

FACTS_MD = """\
# Facts (tier-1 memory: project conventions, tool quirks, lessons learned)

- Repo `analytics` uses `make test`, not pytest directly.
- The staging DB is rebuilt nightly at 02:00 UTC; queries before 02:30 lie.
- User prefers tables over prose for comparisons.

<!-- Injected into the system prompt as a frozen snapshot at session start.
     Budget ~2,200 chars: when full, consolidate — merge entries, drop
     redundancy, keep only what is dense and useful. -->
"""

PROFILE_MD = """\
# Profile (tier-1 memory: who the user is)

- Timezone: America/Chicago.
- Role: ML engineer; ships Python services.
- Writing style to mirror: concise, no hedging.

<!-- Injected alongside facts.md as a frozen snapshot at session start.
     Budget ~1,375 chars. -->
"""

SKILL_MD = """\
---
name: summarize-inbox
description: Summarize unread email into a three-bullet morning brief.
source: self-created
---

# Procedure

1. Fetch unread messages from the mail connector.
2. Cluster by sender domain; collapse threads.
3. Run `scripts/brief.py` to format the three-bullet brief.
4. Confirm with the user before archiving anything.
"""

SKILL_REFERENCE = """\
# Reference: brief format

The morning brief is exactly three bullets:
urgent / needs-reply / FYI. Anything longer gets cut.
"""

SKILL_SCRIPT = '''\
"""Executable helper for the summarize-inbox skill."""


def format_brief(urgent: str, needs_reply: str, fyi: str) -> str:
    return "\\n".join([f"- URGENT: {urgent}",
                       f"- NEEDS REPLY: {needs_reply}",
                       f"- FYI: {fyi}"])


if __name__ == "__main__":
    print(format_brief("contract expires Friday",
                       "PR #42 review requested",
                       "team offsite moved to March"))
'''

CRON_JOBS = {
    "jobs": [
        {
            "name": "morning-brief",
            "schedule_natural": "every weekday at 7:30am",
            "cron": "30 7 * * 1-5",
            "prompt": "Run the summarize-inbox skill and post the brief.",
            "isolated_session": True,
        }
    ],
    "_comment": "The gateway daemon ticks every 60 seconds and runs due "
                "jobs in isolated sessions. Schedules are written in plain "
                "English and converted to cron expressions.",
}

SESSION_EXAMPLE = {
    "platform": "cli",
    "session_id": "example-0001",
    "started_at": "2026-01-01T08:00:00Z",
    "memory_snapshot_injected": True,
}


def build(dest: Path, force: bool = False) -> None:
    if dest.exists() and any(dest.iterdir()) and not force:
        raise SystemExit(f"{dest} already exists and is not empty "
                         f"(use --force to overwrite files).")

    def write(rel: str, content: str) -> None:
        path = dest / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"  wrote {path}")

    print(f"Scaffolding agent home at {dest} ...")
    write("config.json", json.dumps(CONFIG, indent=2) + "\n")
    write("credentials/secrets.json", json.dumps(SECRETS, indent=2) + "\n")
    (dest / "credentials" / "oauth").mkdir(parents=True, exist_ok=True)
    write("credentials/oauth/README.txt",
          "OAuth token cache lives here. Populated at first login.\n")
    write("identity/SOUL.md", SOUL_MD)
    write("memory/facts.md", FACTS_MD)
    write("memory/profile.md", PROFILE_MD)
    write("skills/summarize-inbox/SKILL.md", SKILL_MD)
    write("skills/summarize-inbox/references/brief-format.md",
          SKILL_REFERENCE)
    write("skills/summarize-inbox/scripts/brief.py", SKILL_SCRIPT)
    write("sessions/cli-example.json",
          json.dumps(SESSION_EXAMPLE, indent=2) + "\n")
    write("cron/jobs.json", json.dumps(CRON_JOBS, indent=2) + "\n")
    (dest / "cron" / "runs").mkdir(parents=True, exist_ok=True)
    write("cron/runs/.gitkeep", "")
    (dest / "extensions").mkdir(parents=True, exist_ok=True)
    write("extensions/README.txt",
          "Drop user customizations (hooks, themes, plugins) here.\n")
    (dest / "logs").mkdir(parents=True, exist_ok=True)
    write("logs/.gitkeep", "")

    _init_memory_db(dest / "memory" / "memory.db")
    print("Done. Now run:  python validate.py --home", dest)


def _init_memory_db(path: Path) -> None:
    """Tier-2 memory: SQLite with FTS5 full-text search when available."""
    conn = sqlite3.connect(path)
    try:
        try:
            conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS memories "
                "USING fts5(ts, source, content)"
            )
            kind = "FTS5 virtual table"
        except sqlite3.OperationalError:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS memories "
                "(ts TEXT, source TEXT, content TEXT)"
            )
            kind = "plain table (FTS5 unavailable in this SQLite build)"
        conn.execute(
            "INSERT INTO memories (ts, source, content) VALUES (?, ?, ?)",
            ("2026-01-01T08:05:00Z", "session:example-0001",
             "User asked for the morning brief in table form."),
        )
        conn.commit()
        print(f"  initialized memory.db as {kind}")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", default="hermes-home",
                        help="target directory (default: ./hermes-home)")
    parser.add_argument("--force", action="store_true",
                        help="overwrite files in a non-empty destination")
    args = parser.parse_args()
    build(Path(args.dest), force=args.force)
