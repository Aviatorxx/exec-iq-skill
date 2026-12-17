# Hybrid Tool Routing & Mid-Task Rescue

## 1. CLI vs. Preview Decision Boundary

| Task | Primary Tool | Switch to Preview / GUI When |
| :--- | :--- | :--- |
| Bulk search / replace / rename / move / archive | `exec_iq.py` / Shell / Python | Only to inspect flagged `file:line` exceptions if visual context matters |
| Backup pruning & retention rules | `exec_iq.py prune` (with `--group-regex` and `--trash`) | Escalate unmatched exception files for human decision |
| Asset renames + Markdown link sync | `exec_iq.py rename` | Visually confirm renamed diagrams render cleanly if needed |
| Cover pixel ratio (`5:2`), missing/case-mismatch/unused images | `exec_iq.py assets` | Switch to preview to judge mobile headline legibility, typography, and color contrast |
| Reproducing interactive UI bugs or app-exclusive dialogs | Browser / GUI | Return to CLI/code immediately once the UI step finishes |

**Rule of thumb:** Check paths, counts, and pixel ratios in code; check legibility, layout balance, and interaction in preview.

---

## 2. Three-Step GUI-Drift Check

When an agent starts clicking through files one by one:
1. **Check directory reachability**: Run `python3 "$CLI" probe /expected/dir` to confirm the shell sees the same files shown in Finder/screenshots.
2. **Check prompt wording**: Replace tool-locking phrasing ("open Finder and organize...") with the target directory and desired outcome.
3. **Check where the loop lives**: Typing into a GUI terminal or calling a shell tool once per file still loops in the model. Move the loop into one script.

---

## 3. Mid-Task Rescue

If an agent already edited 8 of 100 files one by one, **do not restart from scratch**:
1. Check whether the rewrite rule is **idempotent** (the replacement text does not still match the search pattern—for example `images/` → `assets/` is idempotent, whereas `images/` → `images/v2/` is *not* unless written with a lookahead regex like `images/(?!v2/)`).
2. Re-run `exec_iq.py replace` in default **dry-run** mode against the directory — already-updated files are untouched, and `replace` refuses non-idempotent patterns by default to prevent double-rewrites like `images/v2/v2/`.
3. Review the preview JSON (plus optional `--plan-out`), then run `--apply --verify-links`.
4. Inspect any exit-code-`3` exceptions (`file:line`), broken links, or case mismatches.

### Copy-Paste Rescue Prompt
- **中文**：接着当前进度做。先读回目录里的实际状态，找出还没处理的文件。把相同操作合并成一段 Bash/Python 脚本批量完成，最后统一核对，告诉我变更数量、验证结果，以及还有哪些需要单独判断的例外。
- **English**: Continue from the current state on disk. Read back which files still need changes, batch the remaining identical edits in one Bash/Python script, verify the result, and report counts, verification status, and any exceptions (`file:line`).
