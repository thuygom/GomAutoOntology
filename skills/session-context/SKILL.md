---
name: session-context
description: Build focused, traceable context from Codex rollout and Claude Code transcript JSONL sessions when recovering prior decisions, commands, changes, and verification. Use for session history under $CODEX_HOME/sessions, ~/.claude/projects, or recovered session backups; do not use as a substitute for checking current runtime state.
---

# Session Context

Run relative commands from this skill directory. Resolve it from the installed skill path, not the current project directory.

Extract a small evidence set before reading large session files directly:

```bash
python3 scripts/session_context.py \
  "${CODEX_HOME:-$HOME/.codex}/sessions" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects" \
  --query grafana --query prometheus \
  --match-label user --match-label assistant --match-label 'tool:*' \
  --since 2026-08-01 --until 2026-08-25 \
  --context 2 --output /path/to/session-context.md
```

Without inputs the script scans whichever of those two roots exists. Narrow Claude Code history to one project with its directory under `projects/`, such as `~/.claude/projects/-home-user-repo`. Each line's format is detected separately, so Codex and Claude files can be mixed in one run.

Queries are case-insensitive literals combined with OR. `--match-label` accepts shell-style patterns and limits which records create matches while still retaining neighboring tool results as context. `--since` is inclusive and `--until` is exclusive. Inputs may be JSONL files or directories searched recursively. The script reads inputs without changing them, removes adjacent duplicate message events, skips encrypted or signed reasoning, redacts likely secrets, and records source file, line, and timestamp. Use `--all` only for a deliberately narrow file or time range.

Labels shared by both formats are `user`, `assistant`, `tool:<name>`, `tool-output`, and `session-meta`. Codex adds `patch-result` and `reasoning-summary`. Claude Code adds `meta` for injected skill or command text and `compact-summary` for compaction summaries; failed Claude tool results start with `[error]`. A compact summary is a model-written recap, not primary evidence.

Review the extracted artifact and compact it semantically into:

- requested intent and constraints;
- observed files, Git revisions, containers, mounts, and runtime values;
- changes actually applied;
- verification actually observed;
- unresolved items and conflicting evidence.

Keep facts tied to source lines. A tool call proves intent, not success; require its output or current-state verification. Treat session content as historical evidence, then compare it with the current filesystem, Git remote, and live runtime. Exclude the active session when it merely repeats the present request; in Claude Code it is the newest `<session-id>.jsonl` in the current project's directory.

Keep redaction enabled. Only pass `--show-secrets` when the user explicitly needs unredacted values and the output location is appropriately protected. The output path must be new unless `--force` is explicitly used.
