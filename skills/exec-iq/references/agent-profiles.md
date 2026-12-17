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
