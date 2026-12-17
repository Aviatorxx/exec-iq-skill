# Exec-IQ (`exec-iq-skill`)

**Let scripts loop; let the agent judge exceptions.**

A cross-agent [Agent Skill (`SKILL.md`)](https://agentskills.io), lightweight always-on rule block, and zero-dependency Python toolkit built for **OpenAI Codex (GPT-6.3 Astra)**, **Google Antigravity (Muse / Neon)**, **Claude Code**, and **Cursor**.

[中文文档 (README.zh-CN.md)](./README.zh-CN.md) · [Security & Safety Model](./SECURITY.md) · [Changelog](./CHANGELOG.md)

---

## Why Exec-IQ?

Frontier multimodal agents can run Bash and control GUIs—yet in practice they often drift into slow, brittle habits: clicking 100 files one by one, calling a shell tool 100 times for 100 files, sorting backups by misleading `mtime`, pausing for routine confirmation after every step, or dumping raw logs into context.

Because a lazy-loaded skill activates *after* an agent already recognizes a batch job, **`exec-iq` combines two layers**:

1. **Always-on rule block (`--with-rules`, ~200 tokens):** Anchored on a real-world tested prompt and cleanly managed via `<!-- exec-iq:start -->` ... `<!-- exec-iq:end -->` markers in `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`, and `~/.claude/CLAUDE.md`. Covers script-first batching, hybrid CLI ↔ preview routing, clear autonomy boundaries (pause only on irreversible/external/ambiguous actions), real-`stderr` self-healing, lean context summaries, and surgical edit scope.
2. **On-demand skill + deterministic CLI (`skills/exec-iq/scripts/exec_iq.py`):** Zero external dependencies (Python 3.9+ stdlib + POSIX shell), dry-run by default, and strict exit codes (`0` clean pass, `2` contract/collision/non-idempotent/plan-drift error, `3` exceptions, broken links, case mismatches, or failed checks).

> **Check paths, counts, and pixel ratios in code; check legibility, layout, and interaction in preview.**

---

## Quick Install

```bash
git clone https://github.com/Aviatorxx/exec-iq-skill.git
cd exec-iq-skill

# Preview actions safely (dry-run)
./install.sh --with-rules --dry-run

# Install skill into verified paths (~/.agents/skills, ~/.gemini/config/skills, ~/.claude/skills, ~/.cursor/skills)
# AND upsert the marked always-on rule block into ~/.codex/AGENTS.md, ~/.gemini/GEMINI.md, ~/.claude/CLAUDE.md
./install.sh --with-rules

# Use English always-on rule instead of default Chinese
./install.sh --with-rules --rule-lang en

# Cleanly uninstall symlinks, archive managed copies in hidden dot-folders, and remove marked rule blocks
./install.sh --with-rules --uninstall
```

> **Codex path note:** `~/.agents/skills` is the documented location. `install.sh` skips `~/.codex/skills` by default so Codex does not load `exec-iq` twice; pass `--target codex` explicitly only if your build requires it. For project-specific paths and retention policies, copy [rules/project-AGENTS.md.template](./rules/project-AGENTS.md.template) to your repo root as `AGENTS.md`.

---

## Deterministic CLI (`scripts/exec_iq.py`)

```bash
CLI="skills/exec-iq/scripts/exec_iq.py"

# 1. Inspect directory, special filenames (spaces/CJK), and available tools
python3 "$CLI" probe ./notes --glob "*.md"

# 2. Bulk Markdown/text replace
#    - Preserves CRLF/LF; protects fenced, 4-space indented, and inline code
#    - Blocks non-idempotent rewrites (e.g. images/ -> images/v2/) unless using lookahead regex
#    - Checks standard, <angle>, reference-style, HTML & Obsidian links case-sensitively
#    - Supports SHA-256 --plan-out / --from-plan TOCTOU locking
python3 "$CLI" replace ./notes --glob "*.md" \
  --find "images/" --replace "assets/" \
  --skip-code-blocks --verify-links --plan-out /tmp/rep.plan.json
python3 "$CLI" replace ./notes --glob "*.md" \
  --find "images/" --replace "assets/" \
  --skip-code-blocks --verify-links --from-plan /tmp/rep.plan.json --apply

# 3. Grouped backup pruning
#    - Requires explicit --group-regex or --single-group
#    - Sorts by filename date + homogeneous same-day revision (-17-10 > -17-2 > -17-full > -17)
#    - Warns on mtime traps; supports reversible --trash deletion
python3 "$CLI" prune ./backups --glob "*.zip" \
  --group-regex '^(?P<group>[a-zA-Z0-9_-]+)-\d{4}-\d{2}-\d{2}' \
  --protect-regex 'manual|archive' --keep 3 --trash

# 4. Batch rename assets + single-pass link sync
#    - Two-phase temp staging prevents chain/swap data loss (1.png->2.png, 2.png->3.png)
#    - Whole-target link parsing prevents substring corruption (01.png never touches 101.png)
python3 "$CLI" rename ./article/assets --docs-dir ./article --find "draft-" --replace "fig-"

# 5. Article / X post image preflight (pixel dimensions, 5:2 cover ratio, broken/case/unused)
python3 "$CLI" assets ./article --cover "*Cover*" --expect-ratio 5:2

# 6. Measure real before/after improvement
#    - Use --variant unseen for generalization testing outside SKILL.md examples
#    - Parses Codex, Claude Code (message-ID deduplicated tokens + cache), and Antigravity JSONL logs
python3 "$CLI" bench init /tmp/bench-unseen --variant unseen
python3 "$CLI" bench verify /tmp/bench-unseen
python3 "$CLI" measure /path/to/before.jsonl /path/to/after.jsonl
```

---

## Tests & CI

17 unit and regression tests run on both Ubuntu and macOS across Python 3.9, 3.11, and 3.13:

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT
