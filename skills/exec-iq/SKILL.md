---
name: exec-iq
description: >-
  Use when the same edit, rename, move, link update, or backup pruning applies
  to many files, when checking Markdown/article image assets, or when an agent
  is clicking or editing files one by one (批量处理、备份清理、配图检查、中途接手).
license: MIT
compatibility: Python 3.9+ standard library only (zero external dependencies) and POSIX shell.
metadata:
  version: "2.2.0"
  author: Aviatorxx
  homepage: https://github.com/Aviatorxx/exec-iq-skill
  category: agent-execution-intelligence
---

# Exec-IQ

Resolve `CLI` to `scripts/exec_iq.py` beside this file (`python3 "$CLI" <command>`).
Exit codes: `0` clean pass, `2` contract/collision/plan-drift error, `3` completed with exceptions, broken links, or failed checks that need review.

## Core Working Habit

Let scripts handle repetitive loops; spend model attention on judgment and exceptions.

1. **Read live state first.** Before editing or resuming work, check the actual directory and files via shell rather than relying on screenshots or memory. When taking over partial progress, re-running `replace` preview is safe only when the replacement is idempotent (the new text does not still match `--find`); `replace` blocks non-idempotent rewrites by default unless you use a lookahead regex or `--allow-non-idempotent`.
2. **Collapse repeated rules at item #2.** If the second file needs semantic judgment, inspect it carefully. If it follows the same rule as the first file, move the loop for items 2..N into a single Bash/Python script or `exec_iq.py` command and collect uncertain lines (`file:line`) as exceptions.
3. **Match the tool to the check.** Use Shell/Python for bulk edits, renames, pruning, link checks, pixel dimensions, and packaging. Switch to GUI or preview when judging visual layout, mobile legibility, color contrast, or interactive behavior, then return to CLI.
4. **Preview before deletes and bulk overwrites.** Before pruning or rewriting many files, lock down the target directory, grouping rule, authoritative date/sort key (prefer filename dates over `mtime`), and protected files (code blocks, manual archives). Use `--plan-out` / `--from-plan` when the workspace could change between preview and apply, and prefer `--trash` for reversible pruning.
5. **Keep routine steps moving, context lean, and scope surgical.** Run local reads, tests, and reversible batch steps continuously without routine approval pauses; pause only for irreversible deletion, external publish/push, or genuine ambiguity. Summarize large outputs instead of dumping raw logs into context, diagnose failures from real stderr, and keep edits scoped to the requested goal. Summarize change counts, verification results, output paths, and exceptions (`file:line`) at the end.

## Optional Deterministic Helpers (`scripts/exec_iq.py`)

Use native Bash or Python whenever a custom script is clearer. Reach for `scripts/exec_iq.py` when you want built-in CRLF preservation, code-block protection, case-sensitive link verification, explicit backup grouping/Trash, two-phase asset renames, or benchmark measurement. All mutating commands (`replace`, `prune`, `rename`) preview by default; pass `--apply` to execute.

- **Environment check**:
  ```sh
  python3 "$CLI" probe /target/dir --glob "*.md"
  ```
- **Bulk Markdown/text replace** (preserves CRLF/LF, protects fenced + 4-space indented + inline code, verifies standard/`<angle>`/reference/Obsidian links case-sensitively):
  ```sh
  python3 "$CLI" replace /target/dir --glob "*.md" \
    --find "images/" --replace "assets/" --skip-code-blocks --verify-links
  ```
- **Grouped backup pruning** (requires `--group-regex` or explicit `--single-group`; sorts by filename date + same-day revision; warns on `mtime` conflicts; supports `--trash`):
  ```sh
  python3 "$CLI" prune /target/backups --glob "*.zip" \
    --group-regex '^(?P<group>[a-zA-Z0-9_-]+)-\d{4}-\d{2}-\d{2}' \
    --protect-regex 'manual|archive' --keep 3 --trash
  ```
- **Batch rename assets + sync Markdown links** (checks collisions & case-only renames, verifies links):
  ```sh
  python3 "$CLI" rename /article/assets --docs-dir /article \
    --find "draft-" --replace "fig-"
  ```
- **Article / X post asset preflight** (dimensions via stdlib/`sips`, cover aspect ratio, broken/case-mismatch links, unused images):
  ```sh
  python3 "$CLI" assets /article --cover "*Cover*" --expect-ratio 5:2
  ```
- **Benchmark & measure before/after improvement**:
  ```sh
  python3 "$CLI" bench init /tmp/exec-iq-bench
  python3 "$CLI" bench verify /tmp/exec-iq-bench
  python3 "$CLI" measure /path/to/before.jsonl /path/to/after.jsonl
  ```
- **Print always-on rule block**:
  ```sh
  python3 "$CLI" snippet --lang zh --marked
  ```

## Prompt & Instruction Review Checklist

When asked to review an `AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, or task prompt for slow click-loops or stalls, judge these five points semantically rather than by keyword counting:

1. **Tool-locking phrasing**: Does the prompt name a GUI app ("open Finder", "click through") instead of the target outcome and directory path?
2. **Micro-pause habits**: Does it ask the agent to stop and confirm after every routine step or narrate every single file?
3. **Ambiguous retention**: Does "keep latest N" leave out who belongs in each group, which date is authoritative (filename vs `mtime`), or what must be protected?
4. **Missing verification boundary**: Is there a clear way to verify the batch result and isolate exceptions (`file:line`)?
5. **Always-on bloat**: Is an always-on rule file carrying long runbooks that belong in an on-demand `SKILL.md`?

## References

- [Routing Matrix & Rescue](references/routing-matrix.md) — CLI vs. preview boundaries and mid-task takeover.
- [Agent Harness Profiles](references/agent-profiles.md) — Verified rule & skill paths for Codex, Antigravity, Claude Code, and Cursor.
- [Research Basis](references/research-basis.md) — Empirical benchmarks and verified citations.
