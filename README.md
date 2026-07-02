# hermes-home-anatomy

An annotated, runnable scaffold of the `~/.hermes` agent home directory —
the single folder that controls everything a Hermes-style personal agent
knows, remembers, and can do — plus a validator that checks its invariants.

## What this does and why

Understanding the layout of an agent's home folder is the difference between
treating the agent as a black box and actually being able to customize it.
The [Hermes agent](https://github.com/NousResearch/hermes-agent) (by Nous
Research) keeps identity, memory, skills, automation, credentials, and state
under one root, and each piece has a distinct job:

| Piece | Job |
| --- | --- |
| `config.json` | Source of truth for everything non-secret: model choice, terminal backend, tool enablement, MCP servers. |
| `credentials/` | API keys and bot tokens (`secrets.json`) and OAuth token cache (`oauth/`). |
| `identity/SOUL.md` | Who the agent *is* — personality, tone, hard limits. Occupies slot #1 of the system prompt, before anything else loads. |
| `memory/facts.md` + `memory/profile.md` | Tier-1 memory: two tiny files (budgets ~2,200 and ~1,375 chars) injected as frozen snapshots at session start. When full, the agent consolidates: merge, dedupe, keep only what's dense. |
| `memory/memory.db` | Tier-2 memory: SQLite with FTS5 full-text indexing for searching past context. |
| `skills/<name>/` | The learning loop. Each skill is self-contained: `SKILL.md` (procedure), `references/` (docs the agent reads), `scripts/` (executable helpers). Skills arrive bundled, from hub taps, or self-created during sessions. |
| `sessions/` | Per-platform session metadata. |
| `cron/` | Scheduled jobs (`jobs.json`) and their outputs (`runs/`). A gateway daemon ticks every 60 s and runs due jobs in isolated sessions; schedules are written in plain English and converted. |
| `extensions/`, `logs/` | User-customization surface and observability/debugging. |

This repo makes that anatomy concrete: `scaffold.py` generates a fully
annotated example of the tree in a local directory (never your real home),
and `validate.py` audits any such directory — structure, JSON validity,
memory budgets, skill completeness, cron job shape, and a check that nothing
in `secrets.json` looks like a real credential.

## Code map

| File | Responsibility |
| --- | --- |
| `scaffold.py` | Generates the example agent home: config, placeholder secrets, `SOUL.md`, tier-1 memory files, a complete sample skill, session metadata, cron jobs, and the FTS5-backed `memory.db` (graceful fallback if the local SQLite lacks FTS5). |
| `validate.py` | Rule-based auditor: required paths, config keys, identity presence/size, memory char budgets, per-skill `SKILL.md`, cron job fields, tier-2 DB readability, placeholder-only secrets. Exit code 1 on errors. |
| `requirements.txt` | Empty of third-party deps — pure standard library. |

## Architecture / data flow

```mermaid
flowchart TD
    S[scaffold.py] -->|writes| H[(agent home directory)]
    H --> C[config.json<br/>models, tools, MCP servers]
    H --> ID[identity/SOUL.md]
    H --> M1[memory/facts.md + profile.md]
    H --> M2[(memory/memory.db<br/>SQLite + FTS5)]
    H --> SK[skills/*/SKILL.md + references + scripts]
    H --> CR[cron/jobs.json -> runs/]
    ID -->|slot 1| P[system prompt at session start]
    M1 -->|frozen snapshot| P
    SK -->|on demand| P
    CR -->|gateway ticks 60s| ISO[isolated job sessions]
    V[validate.py] -->|audits| H
```

## Run it

```bash
# no third-party dependencies needed
python scaffold.py --dest hermes-home
python validate.py --home hermes-home
```

Then break things on purpose: blow past the `facts.md` character budget,
delete a skill's `SKILL.md`, or paste a realistic-looking token into
`secrets.json`, and re-run the validator to watch each invariant trip.

Secrets note: the scaffold writes only `YOUR_*` placeholders. Keep real keys
in environment variables or a secret manager — the validator warns if a
value stops looking like a placeholder.

## Upstream projects

- Hermes agent: https://github.com/NousResearch/hermes-agent
- GEPA (prompt/skill optimization used in the same ecosystem):
  https://github.com/gepa-ai/gepa
