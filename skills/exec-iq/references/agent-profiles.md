# Model-Specific Optimizations & Verified Harness Profiles (Dec 2026)

`exec-iq` uses two complementary layers:
1. **Always-on rule** (~220 tokens, wrapped in `<!-- exec-iq:start -->` ... `<!-- exec-iq:end -->`) — establishes execution habits *before* a skill is triggered while preserving prompt-cache prefix stability.
2. **On-demand skill (`SKILL.md`) + optional `scripts/exec_iq.py`** — loads only on multi-file, backup, asset, or click-loop tasks so ordinary prompts pay zero extra context cost.

---

## Verified Local Paths

| Agent / Harness | Skill Path (Default) | Always-On Global Rule | Verified Implementation Detail |
| :--- | :--- | :--- | :--- |
| **OpenAI Codex** (`GPT-6.3 Astra`) | `~/.agents/skills/exec-iq/` | `~/.codex/AGENTS.md` | Verified in `openai/codex` (`codex-rs/ext/skills/src/host_roots.rs` & `selection.rs`): `$CODEX_HOME/skills` is deprecated; installing the same skill in both `~/.agents/skills` and `~/.codex/skills` sets `skill_count != 1` and breaks plain `$exec-iq` mentions. Project `AGENTS.md` files concatenate root→CWD up to `32 KiB`. |
| **Google Antigravity** (`Gemini 4 Carbon / Neon / Hydrogen`) | `~/.gemini/config/skills/exec-iq/` (also discovers `<repo>/.agents/skills/`) | `~/.gemini/GEMINI.md` (and `<repo>/GEMINI.md` / `AGENTS.md`) | Standalone `GEMINI.md` / `AGENTS.md` files are always active (~1% of Antigravity's 20,000-token rules budget). |
| **Claude Code** (`Claude Opus 5.5 / Sonnet 5.5`) | `~/.claude/skills/exec-iq/` | `~/.claude/CLAUDE.md` | `install.sh --with-rules` upserts the marked block cleanly without overwriting existing `CLAUDE.md` commands or conventions. |
| **Cursor** | `~/.cursor/skills/exec-iq/` (or `<repo>/.agents/skills/`) | `<repo>/.cursor/rules/exec-iq.mdc` | Copy `rules/cursor-exec-iq.mdc` into project rules when needed. |

---

## Model-Family Prompting Optimizations (Verified Against Late-2026 Official Docs)

### 1. OpenAI — GPT-6.3 Astra (`gpt-6.3-astra` / Codex)
*Primary sources:* [GPT-6.3 Astra Prompting Best Practices](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.3-astra#gpt-6.3-astra-prompting-best-practices), [Rethinking Skills and Prompts for GPT-6 Astra](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) (Sep 2026), and `openai/codex` source code.
- **Short, collision-free skill discovery:** 202-character `SKILL.md` description resists Codex's multi-skill truncation; default installer skips deprecated `~/.codex/skills` so `$exec-iq` never collides with `~/.agents/skills`.
- **No broad style/forced-summary leftovers:** Removes broad formatting/style rules and scopes compact reports strictly to batch/multi-step jobs (never forcing a summary + next steps on simple turns).
- **Overcome tentative stops with explicit local permission:** GPT-6 Astra is more cautious than GPT-5.6 Sol and may pause after a first pass; `exec-iq` grants explicit autonomy for local reads, tests, and reversible batches while keeping confirmation on irreversible deletes, external pushes, or deliverable substitutions.
- **Codex system-prompt patterns built in:** Approach switching within task scope when clicking/loops create friction, partial-blocker completion, and evidence-based independent judgment.

### 2. Anthropic — Claude Opus 5.5 / Sonnet 5.5 / Fable 5.2 & Claude Code
*Primary sources:* [Prompting Claude Opus 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5), [Claude Code Best Practices](https://code.claude.com/docs/en/best-practices).
- **Zero legacy "think / write reasoning" coaxing:** On Claude Opus 5.5, thinking is always on (default effort `medium`, which matches or exceeds Opus 5 at `high` in fewer steps/tokens); legacy rules asking the model to "think carefully" slow replies, and asking it to print reasoning in response text can trigger `reasoning_extraction` refusals. `exec-iq` avoids all CoT coaxing.
- **Eliminate premature text-only stops (`stop_reason: "end_turn"`):** Opus 5.5's official guide flags multi-step runs stopping early when the model emits a progress summary announcing the next step *without* a tool call. `exec-iq`'s always-on rule explicitly instructs continuing without ending a turn just to announce the next routine step.
- **Prefix & preserved-thinking cache safety:** Keeping the always-on rule static at session start preserves prompt caching and earlier thinking blocks.
- **Lean `CLAUDE.md` + image tooling synergy:** Only ~10 lines in `CLAUDE.md` (strictly what Claude cannot infer from source code); pairs Opus 5.5's strong chart/screenshot reading with `exec_iq.py assets` for exact pixel/ratio verification.

### 3. Google — Gemini 4 (`gemini-4-carbon`, `gemini-4-neon`, `gemini-4-hydrogen`) & Gemini 3.5 Flash-Lite / Antigravity
*Primary sources:* [Latest Gemini Models](https://aistudio.google.com/docs/latest-model), [Prompt Design Strategies — Agentic Workflows](https://aistudio.google.com/docs/prompting-strategies), [Thinking Levels](https://aistudio.google.com/docs/thinking).
- **Control reasoning via `thinking_level`, not verbose prompts:** Gemini 4 uses `thinking_level` (`low`/`medium`/`high`/`xhigh`; default `high` on Neon/Hydrogen, `medium` on Carbon) with default `temperature`/`top_p`/`top_k` intact. Google explicitly recommends tuning system instructions to **reduce unnecessary tool calls** in agentic workflows.
- **Aligned with Google's official Agentic Workflow dimensions:**
  - *Risk Assessment:* Explicitly separates low-risk reads/probes (execute directly without pausing) from high-risk deletes/overwrites (preview first, `--trash`, `--plan-out`).
  - *Adaptability & Intelligent Persistence:* On non-transient errors, diagnose from real `stderr` and change strategy/arguments rather than repeating the failed call.
  - *Hybrid Perception:* Shell/Python for structure, link integrity, and `5:2` ratios; Preview/Browser strictly for visual layout, typography, and interactive UX.

### 4. DeepSeek — DeepSeek-V4.1-Flash-1214 (`deepseek-flash`, Dec 14, 2026) & DeepSeek-V4-Pro
*Primary sources:* [DeepSeek-V4.1-Flash-1214 Release](https://api-docs.deepseek.com/news/news261214/), [DeepSeek Computer Use Guide](https://api-docs.deepseek.com/guides/computer_use/), [Tool Calls & Deferred Tool Loading](https://api-docs.deepseek.com/guides/tool_calls/).
- **Hybrid Computer Use + PTC synergy:** DeepSeek-V4.1-Flash-1214 introduces native Computer Use (in DeepSeek Harness, Codex `@computer`, and `dsh --profile cua-mcp` for Claude Code/Cursor) and explicitly recommends **PTC (Programmatic Tool Calling) mode** alongside parallel tool calls (`Terminal-Bench 4.1`, `DeepSWE v1.1`). `exec-iq` reinforces that exact split: batch/code via Shell/PTC, reserve Computer Use for visual/app-only actions.
- **Deferred tool loading & strict schemas:** `exec-iq`'s progressive disclosure mirrors DeepSeek's `defer_loading` guidance so inactive skills stay out of context during long-horizon terminal tasks.

### 5. xAI / SpaceXSI — Grok 4.7 (`grok-4.7` / Grok Build) & Cursor
*Primary sources:* [Grok 4.7 Guide](https://docs.grok.com/developers/grok-4-7) (Dec 13, 2026), [Grok Models](https://docs.grok.com/developers/models) (Dec 7, 2026), [Grok Text & Reasoning Best Practices](https://docs.grok.com/developers/model-capabilities/text/best-practices).
- **Cache-friendly immutable prefix:** Grok 4.7 (500K context, configurable `reasoning_effort` `low`/`medium`/`high` default/`xhigh`, default model of Grok Build) maximizes cache hits when requests use a stable `prompt_cache_key` (`x-grok-conv-id`) and append-only history without mutating the system prefix. `exec-iq`'s static marked block (`<!-- exec-iq:start/end -->`) stays constant across turns.
- **Compact outputs for long agent loops:** Grok 4.7's guide notes long agent loops benefit from context compaction and carrying encrypted reasoning across Responses API tool turns; `exec_iq.py`'s capped JSON (`--max-list`) prevents raw output bloat from forcing early compaction.

---

## Measuring Before/After Improvement

Measure on an unseen fixture under your production effort/thinking setting:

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
