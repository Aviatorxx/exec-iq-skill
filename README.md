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
  A cross-agent <code>SKILL.md</code>, ~220-token always-on rule block, and zero-dependency Python safety toolkit tuned for <strong>GPT-6.3 Astra (Codex)</strong>, <strong>Claude 4.6 (Claude Code)</strong>, <strong>Google Gemini / Antigravity</strong>, <strong>DeepSeek</strong>, <strong>Grok 4</strong>, and <strong>Cursor</strong>.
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

## Model-Specific Optimizations

Rather than shipping one bloated legacy prompt that fights modern reasoning models, `exec-iq` aligns with each major model family's official prompting guidance (details in [`references/agent-profiles.md`](skills/exec-iq/references/agent-profiles.md)):

| Model Family / Harness | Specific Pain Point Addressed | How `exec-iq` Optimizes It |
| :--- | :--- | :--- |
| **OpenAI GPT-6.3 Astra** (`Codex` / API) | Broad legacy style rules & forced summaries hurt performance; approval pauses stall batch runs; Computer Use clicks override Shell; sycophancy on challenges. | Aligned with OpenAI's official Astra best practices: **202-char narrow skill description** (resists multi-skill truncation), optional CLI helpers (never forces wrappers), **approach switching on obstacles**, **confirm before substituting deliverables**, **partial-blocker completion**, **evidence-based independent judgment**, and no forced summaries on simple turns. |
| **Anthropic Claude 4.5 / 4.6** (`Opus 4.6` / `Sonnet 4.6` / `Claude Code`) | Follows instructions literally; degrades when `CLAUDE.md` grows >200 lines or includes redundant "double-check" coaxing; 50–100 single-file `Read`/`Edit` turns bloat context. | **~10-line always-on rule** keeps `CLAUDE.md` ultra-lean; checkable boundaries with clear rationale (*why*); replaces repetitive file loops with one script returning **capped high-signal JSON** + deterministic exit codes (`0`/`2`/`3`). |
| **Google Gemini 3 / 4** (`Google Antigravity` / `Gemini CLI`) | Oversized always-on rules eat into the rules budget; mixing untrusted tool dumps with system instructions causes drift; visual preview used for static file checks. | Static ~220-token rule in `~/.gemini/GEMINI.md` (**~1% of Antigravity's 20k rules budget**) + lazy `SKILL.md`; clean **CLI-for-structure vs. Preview-for-visuals** boundary; dry-run and root-escape guards. |
| **DeepSeek** (`V3` / `V3.2` / `R1`) | Manual `"think step-by-step"` CoT coaxing and heavy few-shot templates interfere with native `<think>` reasoning; oversized tool catalogs dilute focus. | **Zero CoT coaxing**, **zero few-shot bloat**, direct outcome + explicit constraint contracts (`--group-regex`, `--keep`, `--verify-links`), and progressive disclosure to defer inactive skill bodies. |
| **xAI Grok 4 / Grok Code & Cursor** | Mutating system prefixes breaks prompt caching (`prompt_cache_key` / `x-grok-conv-id`); assuming file trees causes edits to miss. | **Stable marked rule block** (`<!-- exec-iq:start/end -->`) preserves prefix prompt-cache hits across turns; single-call `probe` grounds live directory state; stderr-driven root-cause fixing; ready-to-drop Cursor `.mdc` rule. |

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
