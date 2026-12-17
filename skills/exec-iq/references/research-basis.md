# Empirical & Research Foundations of Exec-IQ

`exec-iq` brings together local empirical benchmarks and converging agent-systems research.

---

## 1. Local Empirical Benchmarks (Origin Article)

From *GPT-6.3 Astra 降智了？明明能用 Bash，为什么还在一个个点文件？*:

1. **100 Markdown Notes Image-Path Migration**
   - **Setup:** 100 Markdown notes with Chinese and space-containing filenames; 37 notes referenced `images/` across 52 body links; 63 notes were unrelated.
   - **Execution:** Single Bash scan + batch replacement + render/link verification of all 52 targets.
   - **Result:** Median execution time across 5 fresh reconstructions was **0.23 seconds** (from Bash launch to script exit; fixture creation, verification, and model thinking counted separately), 0 residual old paths, 52/52 valid targets, 63 untouched files unchanged.
   - **Behavioral rule of thumb:** Watch what the agent does on item #2. Semantic judgment on item #2 is valuable; repeating an identical click-and-replace sequence means the loop belongs in a script.
2. **14-Archive Backup Cleanup & the `mtime` Trap**
   - **Setup:** 6 daily automated backups each for `blog` and `photos` plus 2 manual archives (14 ZIPs). The oldest backups had their `mtime` bumped to the newest timestamp to simulate re-copied files.
   - **Result:** Sorting by Finder's "Date Modified" would have kept the oldest backup and deleted newer ones. Grouping explicitly (`blog` vs `photos`), sorting by authoritative filename date (`YYYY-MM-DD`), and protecting manual archives deleted 6 old automated backups and kept 8 files. Re-running deleted 0 additional files.
3. **Hybrid CLI ↔ Preview Publishing Workflow**
   - CLI handles renaming images, syncing Markdown references, checking `5:2` cover aspect ratio, and packaging.
   - Visual preview checks mobile readability, typography hierarchy, and color contrast.

---

## 2. Verified Research & Official Guidance

| Source | Verified Finding | How `exec-iq` Applies It |
| :--- | :--- | :--- |
| **CodeAct** — Wang et al., *Executable Code Actions Elicit Better LLM Agents* (ICML 2024, `arXiv:2402.01030`) | Executable code actions outperform single-step JSON actions by supporting loops, variables, control flow, and stderr debugging. | Pushes multi-file loops into single scripts (`exec_iq.py` / Bash / Python). |
| **CoAct-1** — Song et al., *CoAct-1: Computer-using Multi-Agent System with Coding Actions* (ICLR 2026; arXiv v1–v2 titled *Computer-using Agents with Coding as Actions*, `arXiv:2508.03923`) | Routing OSWorld tasks between a coding agent (Bash/Python) and a GUI operator reaches 60.76% success while sharply cutting step counts compared to pure GUI agents. | Hybrid routing matrix: code for deterministic transforms and checks, GUI for perception and interaction. |
| **Screenshots or Tools?** — Fan et al., *Screenshots or Tools? Eliciting Tool Use and Managing Multimodal Context in Hybrid GUI-MCP Computer-Use Agents* (`arXiv:2608.03327`) | Documents an **adoption gap** where agents ignore faster tools and default to GUI clicks. Crucially, adding MCP tools improved a reasoning model by **+4.0 points** but *lowered* a non-reasoning model by **5.9 points**—simply exposing tools is not enough without explicit routing guidance. | Motivates installing the lightweight **always-on rule** (`--with-rules`), since a lazy skill alone loads too late once clicking starts. |
| **Anthropic — Advanced Tool Use & Programmatic Tool Calling** | Two distinct mechanisms with different numbers: **Tool Search** cuts *static tool-definition overhead* by **~85%** (Anthropic); **Programmatic Tool Calling (PTC)** reduces *runtime input tokens* on multi-tool workflows by roughly **24–37%** in third-party measurements, while single-call workflows see no savings. | Separates concise always-on rules (~170 words) from on-demand `SKILL.md` + compact capped JSON outputs. |
| **OpenAI — GPT-6.3 Astra Prompting Best Practices & Computer Use** ([official guide](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.3-astra#gpt-6.3-astra-prompting-best-practices)) | Recommends removing broad formatting/style/forced-summary rules one at a time and A/B testing under production reasoning settings; highlights Codex system-prompt patterns for **independent judgment** (evidence over sycophancy), **task completion** (switch approach when obstructed, finish unblocked parts, ask before substituting deliverables), **progress updates** (~60s cadence, skip idle noise), **writing for others** (keep internal notes out of user comms), and **rendered visual inspection** alongside CLI/dedicated tools. | Short `SKILL.md` description, optional CLI helpers, updated 6-point review checklist, partial-blocker completion, approach switching, evidence-based judgment, and no forced summaries on simple turns. |
| **Anthropic — Claude 4.5 / 4.6 & `CLAUDE.md` Guidance** | Frontier Claude models follow instructions literally, generalize better when rules explain *why*, degrade when `CLAUDE.md` exceeds ~200 lines or includes redundant "double-check" coaxing, and perform best with high-signal, concise tool outputs. | ~10-line always-on rule, capped JSON outputs, deterministic exit codes (`0`/`2`/`3`), zero redundant coaxing. |
| **Google — Gemini 3 / 4 Agentic Workflows & Antigravity Rules** | Recommends compact static system rules separate from dynamic untrusted tool outputs, progressive-disclosure `SKILL.md`, and reserving high-resolution visual inspection for genuine perception tasks. | Compact `~/.gemini/GEMINI.md` (~1% of budget) + lazy `SKILL.md` + CLI-for-structure vs. Preview-for-visuals split. |
| **DeepSeek (V3 / R1) & xAI Grok 4 Guidance** | DeepSeek reasoning models favor zero-shot direct goals with no manual CoT coaxing (`"think step-by-step"`) and deferred tool loading; Grok 4 maximizes prompt-cache hits when static rules remain stable at the prefix and file state is verified via tools. | Direct outcome-driven rules with zero CoT coaxing, lazy skill loading, stable marked rule blocks for prompt caching, and single-call `probe` grounding. |
| **Community Karpathy Coding Guidelines** (community repo compiled from Andrej Karpathy's posts, not authored by Karpathy) & **`obra/superpowers`** | Emphasize simplicity, explicit assumptions, and verifiable outcomes over unverified iteration. | Explicit grouping/key contracts, dry-run previews, non-zero exit codes, and reproducible `bench` + `measure` verification. |
