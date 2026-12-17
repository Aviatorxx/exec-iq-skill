<h1 align="center">
  <img src="docs/assets/banner.svg" width="1120" alt="Exec-IQ — Let scripts loop, let the agent judge exceptions">
</h1>

<p align="center">
  <a href="https://github.com/Aviatorxx/exec-iq-skill/actions/workflows/tests.yml"><img src="https://github.com/Aviatorxx/exec-iq-skill/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/Aviatorxx/exec-iq-skill/releases/latest"><img src="https://img.shields.io/github/v/release/Aviatorxx/exec-iq-skill?color=38bdf8&label=release" alt="Latest Release"></a>
  <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Agent%20Skills-SKILL.md-6366f1" alt="Agent Skills Spec"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B%20stdlib%20only-34d399" alt="Zero Dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-64748b" alt="MIT License"></a>
</p>

<p align="center">
  <strong>Stop watching frontier agents click 100 files one by one.</strong><br>
  A cross-agent <code>SKILL.md</code>, ~220-token always-on rule block, and zero-dependency Python safety toolkit tuned for <strong>GPT-6.3 Astra (Codex)</strong>, <strong>Claude Opus 5.5 / Sonnet 5.5</strong>, <strong>Gemini 4 (Antigravity)</strong>, <strong>DeepSeek-V4.1</strong>, <strong>Grok 4.7</strong>, and <strong>Cursor</strong>.
</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a> · <a href="#quick-start">Quick Start</a> · <a href="#model-specific-optimizations">Model Optimizations</a> · <a href="#why-two-layers">Architecture</a> · <a href="#asking-your-agent">Prompts</a> · <a href="#optional-cli-toolkit">CLI Toolkit</a> · <a href="#measure-before--after">Benchmarks</a>
</p>

---

## Quick Start

Install **both** the on-demand skill and the lightweight always-on rule block in three lines (zero Node.js or `pip` dependencies):

```bash
git clone https://github.com/Aviatorxx/exec-iq-skill.git
cd exec-iq-skill
./install.sh --with-rules
```

Or install the skill package via the open Agent Skills CLI:

```bash
npx skills add Aviatorxx/exec-iq-skill
```

<details>
<summary>Installer options (dry-run, English rules, copy mode, clean uninstall)</summary>

```bash
# Preview every planned symlink and rule update without touching disk
./install.sh --with-rules --dry-run

# Install with English always-on rules instead of the default Chinese rules
./install.sh --with-rules --rule-lang en

# Target specific agents only (Codex reads ~/.agents/skills by default)
./install.sh --target agents,antigravity,claude,cursor --with-rules

# Uninstall cleanly: removes symlinks, archives managed copies in hidden folders,
# and removes only the <!-- exec-iq:start/end --> block without touching your other rules
./install.sh --with-rules --uninstall
```

- **Verified default skill paths:** `~/.agents/skills/exec-iq` (Codex / shared standard), `~/.gemini/config/skills/exec-iq` (Google Antigravity), `~/.claude/skills/exec-iq` (Claude Code), `~/.cursor/skills/exec-iq` (Cursor).
- **Always-on rule targets (`--with-rules`):** `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md`.
- **Project-level conventions:** Copy [`rules/project-AGENTS.md.template`](rules/project-AGENTS.md.template) to your repository root as `AGENTS.md`.

</details>

---

## Why Two Layers?

A lazy-loaded skill only activates *after* an agent already realizes a task is a batch job—by then it may already be clicking through Finder or running 100 single-file tool calls. Conversely, stuffing a 2,000-word manual into `AGENTS.md` dilutes context and degrades reasoning on ordinary tasks.

`exec-iq` splits responsibilities cleanly so **ordinary prompts pay almost zero overhead** while **batch tasks stay fast, safe, and verifiable**:

```mermaid
flowchart LR
    U["User Task"] --> R["Tier 1: Always-On Rule (~220 tokens)<br/>AGENTS.md / GEMINI.md / CLAUDE.md"]
    R -->|"Ordinary chat / single edit"| N["Native Reasoning<br/>(zero skill overhead)"]
    R -->|"Multi-file / cleanup / assets / click-loop"| S["Tier 2: Lazy SKILL.md<br/>(narrow trigger, never forces wrappers)"]
    S -->|"Simple custom batch"| B["Native Bash / Python"]
    S -->|"Safety-critical edge cases"| C["Optional exec_iq.py<br/>(dry-run · code-safe · Trash · plan-lock)"]
    B --> V["Visual Layout / UX?"]
    C --> V
    V -->|"Yes"| G["Switch to Preview / GUI<br/>then return to CLI"]
    V -->|"No"| D["Compact Summary + Exceptions (file:line)"]
```

### Before vs. After

| Everyday Failure Mode | Without `exec-iq` | With `exec-iq` |
| :--- | :--- | :--- |
| **Updating 100 Markdown notes** | Opens files one by one or calls Bash 100 times; rewrites code examples; breaks CRLF | Single script or `exec_iq.py replace`: **0.23s**, protects fenced/indented/inline code, verifies 5 link formats case-sensitively |
| **Pruning "old backups"** | Sorts by `mtime` (corrupted by file copies) or mixes unrelated projects into one bucket | Requires explicit `--group-regex`, sorts by filename date + same-day revision, warns on `mtime` conflicts, supports `--trash` |
| **Taking over mid-task** | Re-edits completed files or double-applies `images/ → images/v2/v2/` | Reads live state on disk; blocks non-idempotent rewrites unless using a lookahead regex |
| **Publishing X / Markdown articles** | Either clicks manually through renames or skips visual legibility checks | Code handles two-phase renames, `5:2` cover pixel check & unused-asset scan (`3.55ms`); Preview handles mobile readability & contrast |
| **Frontier model stalls** | Legacy "confirm after every step" rules trap Astra 6.3 in approval loops & raw-log bloat | Clear local-autonomy boundary, approach switching on obstacles, evidence-based judgment, summarized outputs, zero forced summaries on simple turns |

---

## Model-Specific Optimizations (Dec 2026)

Rather than shipping one bloated legacy prompt that fights modern reasoning models, `exec-iq` is tuned against each vendor's latest official late-2026 prompting & agent documentation (full citations and links in [`references/agent-profiles.md`](skills/exec-iq/references/agent-profiles.md)):

| Model Family / Harness | Specific Pain Point Addressed | How `exec-iq` Optimizes It |
| :--- | :--- | :--- |
| **OpenAI GPT-6.3 Astra** (`gpt-6.3-astra` / `Codex`) | Long skill descriptions get truncated; duplicate skills in `~/.agents/skills` + deprecated `~/.codex/skills` break `$exec-iq` (`codex-rs` `selection.rs`); tentative pauses after first pass; legacy style/summary rules hurt simple turns. | **202-char narrow skill description**, installs cleanly to `~/.agents/skills` (zero duplicate collision), grants explicit local-workflow autonomy, **switches approach on obstacles**, **confirms before substituting deliverables**, finishes unblocked parts first, enforces **evidence-based independent judgment**, and skips forced summaries on simple turns. |
| **Anthropic Claude Opus 5.5 / Sonnet 5.5 / Fable 5.2** (`Claude Code`) | Thinking is always on (`medium` default beats Opus 5 `high` in fewer steps); legacy `"think carefully"` or `"print reasoning"` prompts slow turns or trigger `reasoning_extraction` refusals; multi-step runs can end early with text-only status notes (`end_turn`) instead of a tool call. | **Zero CoT coaxing**, **~10-line `CLAUDE.md` footprint**, explicitly prohibits ending a turn just to announce the next routine step, keeps the prefix static to preserve prompt cache & thinking blocks, and pairs strong visual reading with `exec_iq.py assets` + capped JSON outputs. |
| **Google Gemini 4** (`Carbon` / `Neon` / `Hydrogen` & `3.5 Flash-Lite` / `Antigravity`) | Oversized always-on rules eat into Antigravity's 20k rules budget; excessive tool calls inflate latency; repeating identical failed calls loops instead of adapting. | Uses **~1% of the rules budget** (`~/.gemini/GEMINI.md`) + lazy `SKILL.md`; aligned with Google's official *Risk Assessment* (reads direct, deletes dry-run/`--trash`) and *Intelligent Persistence* (pivot strategy from real `stderr`), with clear **CLI-for-structure vs. Preview-for-visuals** routing. |
| **DeepSeek-V4.1-Flash-1214 & V4-Pro** (`deepseek-flash`, Dec 14, 2026) | V4.1-Flash-1214 adds native Computer Use (DeepSeek Harness, Codex `@computer`, `dsh` MCP) alongside parallel tool calls (`Terminal-Bench 4.1`), where GUI clicks can easily crowd out faster programmatic loops. | Aligns directly with DeepSeek's official **PTC (Programmatic Tool Calling) mode** recommendation and `defer_loading` guidance—batch deterministic ops in Shell/Python, reserve Computer Use for visual/app-only actions. |
| **xAI / SpaceXSI Grok 4.7** (`grok-4.7` / `Grok Build`) & **Cursor** | Mutating the system prefix breaks `prompt_cache_key` (`x-grok-conv-id`) cache hits on 500K-context Responses API loops; verbose tool dumps force premature context compaction. | **Immutable marked rule block** (`<!-- exec-iq:start/end -->`) preserves prefix cache hits across append-only turns; capped CLI outputs (`--max-list`) keep long loops clean; ships ready-to-drop Cursor `.mdc` rules. |

---

## Asking Your Agent

Once installed, state the **outcome and directory** rather than telling the agent to click a GUI app:

- **Bulk Markdown update:** *"Update body image paths from `images/` to `assets/` across `./notes`, leave code examples untouched, verify every local image link case-sensitively, and list any uncertain lines by `file:line`."*
- **Safe backup cleanup:** *"Prune `./backups`, grouped by `blog` and `photos` using the `YYYY-MM-DD` date in each filename. Keep the latest 3 automated backups per group, keep all manual archives, move pruned files to Trash, and preview first."*
- **Mid-task rescue:** *"Continue from the current state on disk. Skip files already finished, batch the remaining identical edits in one script, verify the result, and report counts plus exceptions."*
- **Article / X post preflight:** *"Rename `draft-*` figures in `./article/assets` to `fig-*`, sync all Markdown links, check that the cover is `5:2` with no unused or broken images, then open preview so we can check mobile headline readability."*

---

## Optional CLI Toolkit

Native Bash and Python always stay first-class. Reach for [`skills/exec-iq/scripts/exec_iq.py`](skills/exec-iq/scripts/exec_iq.py) whenever you want built-in safety guards—every mutating command defaults to **dry-run** and exits with deterministic codes (`0` clean pass, `2` contract/collision/non-idempotent/plan-drift error, `3` exceptions/broken links/case mismatches/failed checks).

| Command | Purpose | Key Safety Guards |
| :--- | :--- | :--- |
| `probe` | Single-call workspace inventory & available CLI tools | Flags spaces/CJK filenames; optional `--skip-code-blocks` match scan |
| `replace` | Bulk text/Markdown replacement | Preserves CRLF/LF; protects fenced, 4-space indented & inline code; case-sensitive 5-format link verify; blocks non-idempotent rewrites; `--plan-out`/`--from-plan` SHA-256 lock |
| `prune` | Grouped retention & backup cleanup | Refuses silent single-bucket merges; homogeneous same-day revision sort (`-17-10 > -17-2 > -17-full > -17`); `mtime`-trap warning; reversible `--trash` |
| `rename` | Batch asset rename + Markdown link sync | Two-phase temp staging with rollback (chains `1→2, 2→3` & swaps never overwrite); single-pass whole-target link rewrite (`01.png` never corrupts `101.png`) |
| `assets` | Article / X post image preflight | Pixel dimensions via stdlib/`sips`, cover aspect-ratio check (`5:2`), broken/case-mismatch links, unused orphan images |
| `bench` | Reproducible benchmark fixtures & grader | `--variant unseen` generalization suite; `.exec-iq-bench-fixture` marker prevents `--force` from wiping user folders |
| `measure` | Real session log efficiency comparison | Auto-detects Codex, Claude Code (deduplicated per `message.id` + cache tokens), and Antigravity JSONL logs |
| `snippet` | Export the lightweight always-on rule block | Supports `zh`, `en`, `bilingual`, `--marked`, and Cursor `.mdc` format |

<details>
<summary>Copy-paste CLI examples</summary>

```bash
CLI="skills/exec-iq/scripts/exec_iq.py"

# 1. Code-block-safe Markdown replace with plan lock & case-sensitive link check
python3 "$CLI" replace ./notes --glob "*.md" \
  --find "images/" --replace "assets/" \
  --skip-code-blocks --verify-links --plan-out /tmp/rep.plan.json
python3 "$CLI" replace ./notes --glob "*.md" \
  --find "images/" --replace "assets/" \
  --skip-code-blocks --verify-links --from-plan /tmp/rep.plan.json --apply

# 2. Grouped backup pruning to Trash (dry-run first, add --apply after review)
python3 "$CLI" prune ./backups --glob "*.zip" \
  --group-regex '^(?P<group>[a-zA-Z0-9_-]+)-\d{4}-\d{2}-\d{2}' \
  --protect-regex 'manual|archive' --keep 3 --trash

# 3. Chain-safe asset rename + single-pass link rewrite
python3 "$CLI" rename ./article/assets --docs-dir ./article --map ./rename_map.json --apply

# 4. Article / X post preflight (cover 5:2, broken/case/unused images)
python3 "$CLI" assets ./article --cover "*Cover*" --expect-ratio 5:2
```

</details>

---

## Measure Before & After

Don't take "smarter agent" claims on faith—run an A/B test on an **unseen** fixture (different folder and group names than `SKILL.md`'s examples) and compare your real session logs:

```bash
CLI="skills/exec-iq/scripts/exec_iq.py"

# 1. Generate two identical unseen fixtures (docs-80 + archives-14)
python3 "$CLI" bench init /tmp/bench-before --variant unseen
python3 "$CLI" bench init /tmp/bench-after --variant unseen

# 2. Run the same prompt & model without vs. with exec-iq, then grade both deterministically
python3 "$CLI" bench verify /tmp/bench-before
python3 "$CLI" bench verify /tmp/bench-after

# 3. Compare real Codex / Claude Code / Antigravity JSONL session logs
python3 "$CLI" measure /path/to/before.jsonl /path/to/after.jsonl
```

---

## Research & Safety

- **Research basis:** Anchored on empirical benchmarks and verified papers — *CodeAct* (ICML 2024), *CoAct-1* (ICLR 2026), *Screenshots or Tools?* (`arXiv:2608.03327`), Anthropic Advanced Tool Use / Programmatic Tool Calling, and OpenAI GPT-6.3 Astra & Computer Use guidance. See [`references/research-basis.md`](skills/exec-iq/references/research-basis.md).
- **Safety & CI:** Offline only, zero external dependencies, 17 regression tests passing across **Ubuntu (Python 3.11–3.13)** and **macOS (Python 3.9–3.13)** on every push. See [`SECURITY.md`](SECURITY.md).

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT
