#!/usr/bin/env python3
"""Extract focused, traceable context from Codex rollout and Claude Code transcript JSONL files."""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Record:
    index: int
    line: int
    timestamp: str
    label: str
    text: str


SECRET_RE = re.compile(
    r"(?im)(\b(?:[\w.-]*(?:api[_-]?key|password|passwd|secret|authorization)[\w.-]*|[\w.-]*token)\b"
    r"\s*[\"']?\s*[:=]\s*[\"']?)([^\s,;\"'}]+)"
)
BEARER_RE = re.compile(r"(?i)(\bBearer\s+)[A-Za-z0-9._~+/=-]+")
PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [^-\n]*PRIVATE KEY-----.*?-----END [^-\n]*PRIVATE KEY-----",
    re.DOTALL,
)


def value_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, (value_text(item) for item in value)))
    if isinstance(value, dict):
        preferred = (
            "text", "message", "content", "input", "arguments", "output",
            "summary", "stdout", "stderr",
        )
        parts = [value_text(value[key]) for key in preferred if key in value]
        if any(parts):
            return "\n".join(filter(None, parts))
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if value is None:
        return ""
    return str(value)


def normalize_codex(obj: dict, line: int, index: int) -> list[Record]:
    kind = obj.get("type")
    payload = obj.get("payload") or {}
    timestamp = str(obj.get("timestamp") or "")
    label = ""
    text = ""

    if kind == "session_meta":
        keep = {key: payload[key] for key in ("id", "session_id", "cwd", "git", "cli_version", "source") if payload.get(key)}
        label, text = "session-meta", json.dumps(keep, ensure_ascii=False, sort_keys=True)
    elif kind == "response_item":
        subtype = payload.get("type")
        role = payload.get("role")
        if subtype == "message" and role in {"user", "assistant"}:
            label, text = str(role), value_text(payload.get("content"))
        elif subtype in {"custom_tool_call", "function_call"}:
            label = f"tool:{payload.get('name') or 'unknown'}"
            text = value_text(payload.get("input", payload.get("arguments")))
        elif subtype in {"custom_tool_call_output", "function_call_output"}:
            label, text = "tool-output", value_text(payload.get("output"))
        elif subtype == "reasoning":
            label, text = "reasoning-summary", value_text(payload.get("summary"))
    elif kind == "event_msg" and payload.get("type") in {"user_message", "agent_message"}:
        label = "user" if payload.get("type") == "user_message" else "assistant"
        text = value_text(payload.get("message"))
    elif kind == "event_msg" and payload.get("type") == "patch_apply_end":
        label = "patch-result"
        text = value_text({key: payload.get(key) for key in ("status", "stdout", "stderr", "changes") if payload.get(key)})

    text = text.strip()
    return [Record(index, line, timestamp, label, text)] if label and text and text != "null" else []


def claude_result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, list):
        content = "\n".join(
            item.get("text", "") if item.get("type") == "text" else f"[{item.get('type')}]"
            for item in content if isinstance(item, dict)
        )
    text = value_text(content)
    return f"[error]\n{text}" if block.get("is_error") else text


def normalize_claude(obj: dict, line: int, index: int) -> list[Record]:
    timestamp = str(obj.get("timestamp") or "")
    if obj.get("type") == "summary":
        pairs = [("compact-summary", value_text(obj.get("summary")))]
    else:
        message = obj.get("message") or {}
        content = message.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
        if obj.get("isCompactSummary"):
            text_label = "compact-summary"
        elif obj.get("isMeta"):
            text_label = "meta"
        else:
            text_label = str(message.get("role") or obj.get("type"))
        pairs = []
        # Thinking blocks are signed or redacted; images carry no searchable text.
        for block in blocks:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                pairs.append((text_label, value_text(block.get("text"))))
            elif block.get("type") == "tool_use":
                arguments = json.dumps(block.get("input"), ensure_ascii=False, sort_keys=True)
                pairs.append((f"tool:{block.get('name') or 'unknown'}", arguments))
            elif block.get("type") == "tool_result":
                pairs.append(("tool-output", claude_result_text(block)))
    return [Record(index, line, timestamp, label, text.strip()) for label, text in pairs if text.strip()]


def claude_meta(obj: dict, line: int) -> Record:
    keep = {key: obj[key] for key in ("sessionId", "agentId", "cwd", "gitBranch", "version", "entrypoint") if obj.get(key)}
    text = json.dumps({"agent": "claude-code", **keep}, ensure_ascii=False, sort_keys=True)
    return Record(0, line, str(obj.get("timestamp") or ""), "session-meta", text)


def is_claude(obj: dict) -> bool:
    return obj.get("type") == "summary" or (
        obj.get("type") in {"user", "assistant"} and isinstance(obj.get("message"), dict)
    )


def normalize(obj: dict, line: int, index: int) -> list[Record]:
    return normalize_claude(obj, line, index) if is_claude(obj) else normalize_codex(obj, line, index)


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def iter_records(path: Path, since: datetime | None, until: datetime | None):
    index = 0
    previous: tuple[str, str] | None = None
    meta_pending = True
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line_number, raw in enumerate(stream, 1):
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            records = normalize(obj, line_number, index)
            # Claude transcripts have no session_meta line; derive one from the first emitted message.
            if meta_pending and records and is_claude(obj) and obj.get("sessionId"):
                records.insert(0, claude_meta(obj, line_number))
            for record in records:
                if record.timestamp and (since or until):
                    try:
                        stamp = parse_time(record.timestamp)
                    except ValueError:
                        continue
                    if since and stamp < since or until and stamp >= until:
                        continue
                fingerprint = (record.label, record.text)
                if fingerprint == previous:
                    continue
                previous = fingerprint
                if record.label == "session-meta":
                    meta_pending = False
                yield Record(index, record.line, record.timestamp, record.label, record.text)
                index += 1


def find_jsonl(inputs: list[str]) -> list[Path]:
    found: set[Path] = set()
    for raw in inputs:
        path = Path(raw).expanduser()
        if path.is_file() and path.suffix == ".jsonl":
            found.add(path.resolve())
        elif path.is_dir():
            found.update(item.resolve() for item in path.rglob("*.jsonl") if item.is_file())
        else:
            raise SystemExit(f"Input is not a JSONL file or directory: {path}")
    return sorted(found)


def redact(text: str) -> str:
    text = PRIVATE_KEY_RE.sub("[REDACTED PRIVATE KEY]", text)
    text = BEARER_RE.sub(r"\1[REDACTED]", text)
    return SECRET_RE.sub(r"\1[REDACTED]", text)


def shorten(text: str, limit: int, terms: list[str] | None = None) -> str:
    if len(text) <= limit:
        return text
    folded = text.casefold()
    positions = sorted({folded.find(term) for term in terms or [] if folded.find(term) >= 0})
    if positions:
        positions = positions[:4]
        window = max(200, (limit - 100) // len(positions))
        excerpts = []
        for position in positions:
            start = max(0, position - window // 2)
            end = min(len(text), start + window)
            excerpts.append(
                ("... " if start else "") + text[start:end] + (" ..." if end < len(text) else "")
            )
        return "\n\n... [separate match excerpt] ...\n\n".join(excerpts)
    half = max(1, (limit - 80) // 2)
    omitted = len(text) - half * 2
    return f"{text[:half]}\n\n... [{omitted} chars omitted] ...\n\n{text[-half:]}"


def render_file(path: Path, terms: list[str], match_labels: list[str], include_all: bool, context: int,
                since: datetime | None, until: datetime | None,
                max_entry: int, show_secrets: bool) -> tuple[str, int, int]:
    records = list(iter_records(path, since, until))
    folded = [record.text.casefold() for record in records]
    hits = [
        i for i, text in enumerate(folded)
        if (not match_labels or any(fnmatch.fnmatchcase(records[i].label, pattern) for pattern in match_labels))
        and (include_all or any(term in text for term in terms))
    ]
    if not hits:
        return "", 0, 0
    selected = set()
    for hit in hits:
        selected.update(range(max(0, hit - context), min(len(records), hit + context + 1)))
    chunks = [f"## Session `{path.name}`\n\nSource: `{path}`\n"]
    hit_set = set(hits)
    for i in sorted(selected):
        record = records[i]
        marker = "MATCH" if i in hit_set else "context"
        body = record.text if show_secrets else redact(record.text)
        body = shorten(body, max_entry, terms if i in hit_set else None).replace("\n", "\n    ")
        chunks.append(
            f"\n### {marker} · line {record.line} · {record.timestamp or 'no timestamp'} · {record.label}\n\n"
            f"    {body}\n"
        )
    return "".join(chunks), len(hits), len(selected)


def self_test() -> None:
    obj = {"timestamp": "2026-08-19T00:00:00Z", "type": "response_item", "payload": {
        "type": "message", "role": "user", "content": [{"type": "input_text", "text": "Grafana token=abc123"}]
    }}
    [record] = normalize(obj, 7, 0)
    assert record.label == "user" and "Grafana" in record.text
    assert redact(record.text) == "Grafana token=[REDACTED]"
    claude_user = {"type": "user", "timestamp": "2026-10-23T00:00:00Z", "sessionId": "s1",
                   "message": {"role": "user", "content": "Deploy Grafana"}}
    assert [(r.label, r.text) for r in normalize(claude_user, 1, 0)] == [("user", "Deploy Grafana")]
    claude_assistant = {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "thinking", "thinking": "", "signature": "sig"},
        {"type": "text", "text": "Checking"},
        {"type": "tool_use", "name": "Write", "input": {"file_path": "a.txt", "content": "x"}},
    ]}}
    assert [(r.label, r.text) for r in normalize(claude_assistant, 2, 0)] == [
        ("assistant", "Checking"), ("tool:Write", '{"content": "x", "file_path": "a.txt"}'),
    ]
    claude_result = {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "is_error": True, "content": [{"type": "text", "text": "denied"}, {"type": "image"}]},
    ]}}
    assert [(r.label, r.text) for r in normalize(claude_result, 3, 0)] == [("tool-output", "[error]\ndenied\n[image]")]
    claude_meta_message = {**claude_user, "isMeta": True}
    assert normalize(claude_meta_message, 4, 0)[0].label == "meta"
    assert normalize({"type": "summary", "summary": "Fixed login"}, 5, 0)[0].label == "compact-summary"
    assert redact("OPENAI_API_KEY=sk-test") == "OPENAI_API_KEY=[REDACTED]"
    assert redact("connection-token=abc") == "connection-token=[REDACTED]"
    assert redact("input_tokens=123 max_output_tokens: 456") == "input_tokens=123 max_output_tokens: 456"
    assert parse_time("2026-08-19").isoformat() == "2026-08-19T00:00:00+00:00"
    print("self-test: ok")


def main() -> int:
    default_roots = [
        Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions",
        Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects",
    ]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="*", default=[str(root) for root in default_roots if root.is_dir()])
    parser.add_argument("--query", action="append", default=[], help="case-insensitive literal; repeat for OR")
    parser.add_argument("--match-label", action="append", default=[], help="shell-style label pattern allowed to create matches")
    parser.add_argument("--all", action="store_true", help="include every supported record in the selected scope")
    parser.add_argument("--since", help="inclusive ISO timestamp or date")
    parser.add_argument("--until", help="exclusive ISO timestamp or date")
    parser.add_argument("--context", type=int, default=2, help="neighboring supported records per match")
    parser.add_argument("--max-entry-chars", type=int, default=6000)
    parser.add_argument("--max-output-chars", type=int, default=500000)
    parser.add_argument("--show-secrets", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--force", action="store_true", help="allow replacing an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if not args.query and not args.all:
        parser.error("provide at least one --query, or deliberately pass --all")
    if args.context < 0 or args.max_entry_chars < 200 or args.max_output_chars < 1000:
        parser.error("context must be nonnegative and output limits must be practical")
    if not args.inputs:
        parser.error("no inputs given and no default session root exists")

    paths = find_jsonl(args.inputs)
    if args.output and args.output.exists() and not args.force:
        parser.error(f"output exists (pass --force to replace): {args.output}")
    if args.output and args.output.resolve() in paths:
        parser.error("output must not be one of the input JSONL files")

    since = parse_time(args.since) if args.since else None
    until = parse_time(args.until) if args.until else None
    terms = [query.casefold() for query in args.query]
    sections = []
    total_hits = total_records = 0
    for path in paths:
        section, hits, selected = render_file(
            path, terms, args.match_label, args.all, args.context, since, until,
            args.max_entry_chars, args.show_secrets,
        )
        if section:
            sections.append(section)
            total_hits += hits
            total_records += selected

    header = (
        "# Agent Session Context\n\n"
        f"- Inputs scanned: {len(paths)} JSONL files\n"
        f"- Sessions matched: {len(sections)}\n"
        f"- Matching records: {total_hits}\n"
        f"- Records emitted with context: {total_records}\n"
        f"- Query (OR): {', '.join(args.query) if args.query else '[all records]'}\n"
        f"- Match labels: {', '.join(args.match_label) if args.match_label else '[all labels]'}\n"
        f"- Time range: {args.since or '[start]'} <= timestamp < {args.until or '[end]'}\n"
        f"- Secrets redacted: {'no' if args.show_secrets else 'yes'}\n\n"
    )
    output = header + "\n".join(sections)
    if len(output) > args.max_output_chars:
        output = output[:args.max_output_chars] + "\n\n[output truncated by --max-output-chars]\n"

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
        print(f"wrote {args.output} ({total_hits} matches across {len(sections)} sessions)")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
