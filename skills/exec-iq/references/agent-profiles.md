# Model-Specific Optimizations & Verified Harness Profiles

`exec-iq` uses two complementary layers:
1. **Always-on rule** (~220 tokens, wrapped in `<!-- exec-iq:start -->` ... `<!-- exec-iq:end -->`) — establishes execution habits *before* a skill is triggered while preserving prompt-cache stability.
2. **On-demand skill (`SKILL.md`) + optional `scripts/exec_iq.py`** — loads only on multi-file, backup, asset, or click-loop tasks so ordinary prompts pay zero extra context cost.

---

## Verified Local Paths

| Agent / Harness | Skill Path (Default) | Always-On Global Rule | Notes |
| :--- | :--- | :--- | :--- |
| **OpenAI Codex (GPT-6.3 Astra)** | `~/.agents/skills/exec-iq/` | `~/.codex/AGENTS.md` | `~/.agents/skills` is the documented location. Avoid installing to both `~/.agents/skills` and `~/.codex/skills` unless you confirmed your Codex build does not double-load them. Put repo-specific rules in `<repo>/AGENTS.md`. |
| **Google Antigravity (Gemini / Muse / Neon)** | `~/.gemini/config/skills/exec-iq/` (also discovers `<repo>/.agents/skills/`) | `~/.gemini/GEMINI.md` (and `<repo>/GEMINI.md` / `AGENTS.md`) | Standalone `GEMINI.md` / `AGENTS.md` files are always active (~1% of the 20k-token rules budget). |
| **Claude Code (Claude 4.5 / 4.6)** | `~/.claude/skills/exec-iq/` | `~/.claude/CLAUDE.md` | `install.sh --with-rules` upserts the marked block without touching your existing `CLAUDE.md` lines. |
| **Cursor** | `~/.cursor/skills/exec-iq/` (or `<repo>/.agents/skills/`) | `<repo>/.cursor/rules/exec-iq.mdc` | Copy `rules/cursor-exec-iq.mdc` into project rules when needed. |

---

## Model-Family Prompting Optimizations

### 1. OpenAI GPT-6.3 Astra (Codex / API)
Aligned with [OpenAI's GPT-6.3 Astra Prompting Best Practices](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.3-astra#gpt-6.3-astra-prompting-best-practices):
- **Strip broad legacy rules one at a time:** Removes broad formatting/style rules and forced "always append summary + next steps" templates that hurt Astra on simple turns; scopes compact reports strictly to batch/multi-step jobs.
- **Approach switching & no silent substitution:** Instructs Astra to switch to a more direct approach within task scope when clicking or single-file loops stall execution, while checking before substituting a different deliverable.
- **Partial-blocker completion:** Finishes all unambiguous items in a batch first and explains specifically what stayed blocked and why (`file:line`).
- **Evidence-based independent judgment:** Encourages defending sound reasoning, investigating when unsure, and correcting specific errors cleanly instead of sycophancy.
- **Short skill description & optional helpers:** 202-character `SKILL.md` description resists truncation in multi-skill installs; `exec_iq.py` is positioned as optional so native Bash/Python stays unobstructed.

### 2. Anthropic Claude 4.5 / 4.6 (Opus 4.6 / Sonnet 4.6 / Claude Code)
Aligned with Anthropic's Claude 4.x & Claude Code guidance:
- **Ultra-lean `CLAUDE.md` footprint:** Always-on block is ~10 lines (well within Anthropic's <200-line guideline) and focuses strictly on behavioral habits the repo itself cannot communicate.
- **Literal, checkable rules with clear rationale ("why"):** Every rule states concrete, verifiable boundaries (e.g., filename date over `mtime`, real `stderr` diagnosis, capped outputs to avoid context dilution) without redundant "double-check everything" coaxing that slows adaptive thinking.
- **High-signal tool outputs & batched execution:** Replaces 50–100 sequential `Read`/`Edit` turns with a single script returning capped JSON (`--max-list`) and deterministic exit codes (`0`/`2`/`3`).

### 3. Google Gemini 3 / 4 (Google Antigravity / Gemini CLI)
Aligned with Google's Gemini agentic workflow & Antigravity customization guidance:
- **Static rules vs. dynamic data separation:** Keeps static always-on rules compact in `~/.gemini/GEMINI.md` and loads heavy workflows lazily via `SKILL.md`, preserving attention budget and keeping prompt-injection surfaces isolated from untrusted file contents.
- **Hybrid CLI ↔ visual perception split:** Uses shell/Python for deterministic structure, pixel ratios, and link checks, switching deliberately to browser/preview inspection only when visual legibility, rendered frames, or interactive UX require multimodal perception.

### 4. DeepSeek (V3 / V3.2 / R1)
Aligned with DeepSeek's official reasoning & tool-use guidance:
- **Zero-shot direct goals, zero CoT coaxing:** Avoids legacy `"think step-by-step"` prompts and bloated few-shot templates that interfere with native `<think>` blocks; states exact outcomes and verifiable constraints directly.
- **Deferred / narrow skill loading:** Progressive disclosure keeps inactive skill instructions out of context so reasoning focus stays sharp.

### 5. xAI Grok (Grok 4 / Grok Code) & Cursor
Aligned with xAI's prompt-caching and coding-agent guidance:
- **Cache-friendly static prefix:** Marked always-on rules (`<!-- exec-iq:start/end -->`) remain static at the prompt prefix across turns, preserving prompt-cache hits (`prompt_cache_key` / `x-grok-conv-id`).
- **Ground live state & real stderr loops:** `probe` verifies live directory contents in one call instead of assuming paths; error handling anchors on actual `stderr` tracebacks.

---

## Measuring Before/After Improvement

Don't guess whether the rule and skill help—measure on an unseen fixture under your production reasoning setting:

```sh
CLI="skills/exec-iq/scripts/exec_iq.py"

# 1. Create identical benchmark folders (--variant unseen avoids testing on SKILL.md examples)
python3 "$CLI" bench init /tmp/bench-before --variant unseen
python3 "$CLI" bench init /tmp/bench-after --variant unseen

# 2. Run the same prompt on /tmp/bench-before (without exec-iq) and /tmp/bench-after (with exec-iq)

# 3. Verify end-state correctness deterministically (exit 0 = all checks passed)
python3 "$CLI" bench verify /tmp/bench-before
python3 "$CLI" bench verify /tmp/bench-after

# 4. Compare real session logs (Codex, Claude Code, or Antigravity JSONL)
python3 "$CLI" measure /path/to/before.jsonl /path/to/after.jsonl
```

Compare four numbers:
- `bench verify` pass/fail (code-block preservation, case-sensitive links, poisoned-`mtime` retention)
- `total_tool_calls` and `shell_share`
- `calls_in_same_tool_streaks_ge3` (heuristic: >=3 consecutive calls to the exact same file/GUI tool)
- `wall_seconds` and deduplicated token totals (`input_non_cached`, `cache_read`, `cache_creation`, `output`)
