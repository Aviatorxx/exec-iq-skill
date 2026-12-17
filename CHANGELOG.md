# Changelog

All notable changes to `exec-iq-skill` will be documented in this file.

## [2.5.0] - 2026-12-17

### Changed
- Updated all model optimization profiles, README tables, and verified primary-source citations to the **December 2026** frontier lineup via live official documentation (Context7 + Firecrawl):
  - **OpenAI:** `GPT-6.3 Astra` (`gpt-6.3-astra`), *Rethinking Skills and Prompts for GPT-6 Astra*, and `openai/codex` Rust skill-selection source (`~/.agents/skills` vs. deprecated `$CODEX_HOME/skills`).
  - **Anthropic:** `Claude Opus 5.5` / `Sonnet 5.5` / `Fable 5.2` & Claude Code — added explicit anti-early-stop clause ("do not end a turn just to announce the next routine step") and `reasoning_extraction` / CoT-coaxing removal check.
  - **Google:** `Gemini 4 Carbon / Neon / Hydrogen` & `Gemini 3.5 Flash-Lite` (Google Antigravity) — `thinking_level`, Risk Assessment, and Intelligent Persistence alignment.
  - **DeepSeek:** `DeepSeek-V4.1-Flash-1214` (Dec 14, 2026) & `DeepSeek-V4-Pro` — Computer Use + PTC mode, parallel tool calls, and `defer_loading` alignment.
  - **xAI / SpaceXSI:** `Grok 4.7` (`grok-4.7` / Grok Build, Dec 2026) — Responses API encrypted reasoning, `prompt_cache_key` immutable prefix, and compact long-loop outputs.

## [2.4.0] - 2026-12-17

### Added
- Dedicated **Model-Specific Optimizations** section in `README.md`, `README.zh-CN.md`, `references/agent-profiles.md`, and `references/research-basis.md`, documenting concrete optimizations aligned with official guidance across **OpenAI GPT-6.3 Astra (Codex)**, **Anthropic Claude 4.5 / 4.6 (Opus / Sonnet & Claude Code)**, **Google Gemini 3 / 4 (Antigravity / Gemini CLI)**, **DeepSeek (V3 / R1)**, and **xAI Grok 4 / Cursor**.

## [2.3.0] - 2026-12-17

### Changed
- Aligned always-on rules, `SKILL.md`, and `references/agent-profiles.md` directly with OpenAI's official **GPT-6.3 Astra Prompting Best Practices**:
  - Added **approach switching within task scope** when an obstacle/friction stalls work, paired with explicit **"confirm before substituting a different deliverable"** guard.
  - Added **evidence-based independent judgment** (defend reasoning that holds, investigate when unsure, correct specific errors directly) to reduce sycophancy.
  - Added **partial-blocker completion** (finish unambiguous batch items first, explain what stayed blocked and why).
  - Scoped compact batch summaries strictly to batch/multi-step jobs so simple turns never suffer forced boilerplate summaries.
  - Upgraded the `SKILL.md` prompt review checklist to 6 points including broad legacy style/formatting/forced-summary pruning.

## [2.2.0] - 2026-12-17

### Changed
- Tightened `SKILL.md` trigger precision and explicitly positioned `scripts/exec_iq.py` as an optional safety helper (preferring native Bash/Python when simpler) so frontier models like GPT-6.3 Astra are never over-constrained.
- Upgraded the always-on rule block (`rules/section05-zh.md`, `rules/section05-en.md`) with clear local-autonomy vs. irreversible-confirmation boundaries, real-`stderr` root-cause recovery, context-lean output summarization, and surgical edit scope while preserving the author's tested Section 05 style.

### Added
- Cross-OS GitHub Actions CI (`.github/workflows/tests.yml`: Ubuntu + macOS × Python 3.9, 3.11, 3.13).
- `SECURITY.md` documenting the offline, zero-dependency, dry-run-by-default data-safety model.
- `rules/GEMINI.md.snippet` and `rules/project-AGENTS.md.template` for repository-level conventions.

## [2.1.0] - 2026-12-17

### Fixed
- **`rename` chain & swap data loss:** All file renames now execute in two phases via unique temporary filenames with rollback, so chains (`1.png -> 2.png`, `2.png -> 3.png`) and swaps (`a.png <-> b.png`) never overwrite files.
- **`rename` link cascade & substring corruption:** Rewrites only whole parsed link targets in a single pass, preventing `1.png -> 2.png` from cascading into `3.png` and preventing `01.png -> cover.png` from corrupting `101.png` into `1cover.png`.
- **`bench init --force` safety:** Writes a `.exec-iq-bench-fixture` marker on creation and refuses `--force` on any non-empty directory lacking that marker so user folders can never be wiped.
- **`prune` mixed same-day suffix crash:** Uses homogeneous `(int, int, str)` revision sort keys so mixing `blog-2026-12-17.zip` and `blog-2026-12-17-full.zip` never raises `TypeError`.
- **`replace` non-idempotent double-apply:** Blocks replacements where `--replace` still matches `--find` (e.g., `images/ -> images/v2/`) with exit code `2` unless using a lookahead regex or explicit `--allow-non-idempotent`.
- **`measure` Claude Code token inflation:** Deduplicates assistant `usage` by `message.id` / `requestId` and reports `cache_read` and `cache_creation` tokens separately; tightens streak heuristic to same-tool streaks (`>= 3` consecutive calls of the same file/GUI tool).
- **Citations:** Completed full title for `arXiv:2608.03327` and clarified Anthropic PTC savings as third-party measurements (~24–37%).

### Added
- **`bench init --variant unseen`**: Generalization fixture (`docs-80` + `archives-14`) using unseen folder and group names outside `SKILL.md` examples.

## [2.0.0] - 2026-12-17

### Fixed
- **`prune` grouping safety:** Refuses to run without explicit `--group-regex` or `--single-group` (eliminates silent single-bucket deletion), reporting detected filename prefixes with exit code `2`.
- **`prune` same-day revision ordering:** Properly ranks `-17-2.zip` newer than `-17.zip` and `-17-10.zip` newer than `-17-2.zip` using natural stem-revision sorting.
- **`replace` line-ending preservation:** Reads and writes with `newline=""` so CRLF files are no longer rewritten to LF.
- **`replace --skip-code-blocks`:** Now protects CommonMark 4-space / tab indented code blocks in addition to fenced code blocks and inline code spans.
- **`--verify-links` coverage & case sensitivity:** Verifies standard, `<angle-bracket>`, reference-style `[ref]:`, HTML `<img src>`, and Obsidian `![[...]]` links, and catches case mismatches (`case.png` vs `Case.png`) even on case-insensitive macOS filesystems.
- **Standardized non-zero exit codes:** `0` clean pass, `2` contract/collision/plan-drift error, `3` unresolved exceptions, broken links, case mismatches, or failed checks.
- **Capped JSON output lists:** All lists (`touched_files`, `exceptions`, `broken_links`, `case_mismatches`, `protected`, etc.) respect `--max-list` with explicit `*_count` and `*_truncated` fields.
- **Installer duplicate-skill bug:** Archives backups and uninstalled copies into hidden `.exec-iq-backup.XXXXXXXX` directories so agents never double-load archived `SKILL.md` files.
- **Citations:** Updated CoAct-1 ICLR 2026 title, separated Anthropic Tool Search (~85% definition savings) from Programmatic Tool Calling (~20–40% runtime input-token savings), added Screenshots-or-Tools reasoning vs. non-reasoning nuance, and clarified Karpathy community repo attribution.

### Added
- **`prune --trash` / `--trash-dir`** for reversible deletion to OS Trash or a quarantine directory.
- **`--plan-out` / `--from-plan`** SHA-256 plan locking on `replace` and `prune` to prevent TOCTOU drift between preview and apply.
- **`rename`** subcommand to batch-rename asset files and sync Markdown/HTML/Obsidian links with collision and case-only rename handling.
- **`assets`** subcommand for Markdown/X article image preflight (pixel dimensions via pure Python + `sips`, cover aspect-ratio checks such as `5:2`, broken/case-mismatch links, and unused images).
- **`bench init` / `bench verify`** to generate and deterministically grade the 100-note and 14-backup benchmark fixtures.
- **`measure`** subcommand to parse real Codex, Claude Code, and Google Antigravity JSONL transcripts and compute before/after tool-call, streak, and wall-time deltas.
- **`install.sh --with-rules`** to cleanly insert/update/remove marked `<!-- exec-iq:start/end -->` blocks using the author's tested Section 05 prompt in `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`, and `~/.claude/CLAUDE.md`.

### Changed
- Removed the regex-based `audit` numeric score; replaced it with a 5-point semantic review checklist in `SKILL.md`.
- Shortened `SKILL.md` frontmatter `description`, softened wording to align with OpenAI Astra guidance, and narrowed default installer targets to verified platforms (`agents`, `antigravity`, `claude`, `cursor`).

## [1.0.0] - 2026-12-17
- Initial release.
