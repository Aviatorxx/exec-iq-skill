# Verified Agent Harness Profiles

`exec-iq` uses two complementary layers:
1. **Always-on rule** (anchored on the author's tested Section 05 prompt, wrapped in `<!-- exec-iq:start -->` ... `<!-- exec-iq:end -->`) — prevents click-loops *before* a skill is triggered.
2. **On-demand skill (`SKILL.md`) + `scripts/exec_iq.py`** — loads when the task involves bulk edits, renames, backup pruning, asset checks, or benchmarking.

---

## Verified Local Paths

| Agent | Skill Path (Default) | Always-On Global Rule | Notes |
| :--- | :--- | :--- | :--- |
| **OpenAI Codex (GPT-6.3 Astra)** | `~/.agents/skills/exec-iq/` | `~/.codex/AGENTS.md` | `~/.agents/skills` is the documented location. Avoid installing to both `~/.agents/skills` and `~/.codex/skills` unless you have verified your Codex version does not double-load them. Put repo-specific naming/build rules in `<repo>/AGENTS.md`. |
| **Google Antigravity (Muse / Neon)** | `~/.gemini/config/skills/exec-iq/` (also discovers `<repo>/.agents/skills/`) | `~/.gemini/GEMINI.md` (and `<repo>/GEMINI.md` or `<repo>/AGENTS.md`) | Standalone `GEMINI.md` / `AGENTS.md` files are always active without special frontmatter. Verify visibility in Antigravity's Customizations panel after installing. |
| **Claude Code** | `~/.claude/skills/exec-iq/` | `~/.claude/CLAUDE.md` | Use `install.sh --with-rules` to upsert the marked block cleanly without overwriting existing instructions. |
| **Cursor** | `~/.cursor/skills/exec-iq/` (or `<repo>/.agents/skills/`) | `<repo>/.cursor/rules/exec-iq.mdc` | Copy `rules/cursor-exec-iq.mdc` into project rules when needed. |

---

## GPT-6.3 Astra Prompting Alignment

Following [OpenAI's GPT-6.3 Astra Prompting Best Practices](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.3-astra#gpt-6.3-astra-prompting-best-practices):

- **Prune broad legacy rules one at a time:** Remove broad formatting, coding-style, or mandatory "always append summary + next steps" rules from your `AGENTS.md`, testing each change under the same reasoning effort (`low`/`medium`/`high`/`xhigh`) you use in production.
- **Approach switching & no silent substitution:** If a chosen approach creates an obstacle or stalls execution (such as clicking files one by one), switch approaches within task scope and continue—while checking with the user before substituting a different deliverable.
- **Partial-blocker completion:** When only part of a batch hits an exception or missing dependency, complete the unambiguous items first and report specifically what could not be finished and why.
- **Evidence-based independent judgment:** Evaluate user feedback or challenges on the merits; defend reasoning that holds against evidence, investigate when unsure, and correct specific errors directly.
- **Progress updates & clean communication:** For long-running / Persistent-mode tasks, share brief updates at natural boundaries (~60s cadence when state changes; skip routine pings when idle) and keep internal deliberations out of user-facing messages.

---

## Measuring Before/After Improvement

Don't guess whether the rule and skill actually help—measure on the same task and reasoning setting:

```sh
CLI="skills/exec-iq/scripts/exec_iq.py"

# 1. Create identical benchmark folders (use --variant unseen to avoid testing on examples quoted in SKILL.md)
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
- `bench verify` pass/fail (especially code-block preservation, case-sensitive links, and poisoned-`mtime` backup retention)
- `total_tool_calls` and `shell_share`
- `calls_in_same_tool_streaks_ge3` (heuristic: >=3 consecutive calls to the exact same file/GUI tool, not mixed `Read -> Read -> Edit`)
- `wall_seconds` and deduplicated token totals (`input_non_cached`, `cache_read`, `cache_creation`, `output`)
