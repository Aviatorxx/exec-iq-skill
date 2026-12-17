# Exec-IQ (`exec-iq-skill`) — 跨平台 AI Agent 执行增智套件

**让脚本去循环，让 Agent 处理例外。**

面向 **OpenAI Codex（GPT-6.3 Astra）**、**Google Antigravity（Muse / Neon）**、**Claude Code** 与 **Cursor** 的标准 [Agent Skill (`SKILL.md`)](https://agentskills.io) + 常驻极简规则 + 零依赖 Python 批处理与实测工具箱。

[English README](./README.md) · [安全与防误删设计 (SECURITY.md)](./SECURITY.md) · [更新日志 (CHANGELOG.md)](./CHANGELOG.md)

---

## 为什么要做 Exec-IQ？

前沿多模态 Agent 明明能跑 Bash、又能操作界面，实战中却常出现令人着急的“降智表现”：一个个点开 100 个文件、哪怕用了 Bash 也 1 个文件调 1 次工具、按失真的 `mtime` 删错旧备份、沿用旧提示词每步停顿请示，或者把整屏原始日志灌进上下文导致越跑越笨。

因为按需 Skill 只有在模型已经意识到“这是批处理”之后才会加载，**`exec-iq` 采用双层联动设计**：

1. **常驻规则层（`--with-rules`，约 375 字 / ~220 tokens）**：以实测文章第 05 节为核心，通过 `<!-- exec-iq:start -->` ... `<!-- exec-iq:end -->` 标记安全写入 `~/.codex/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.claude/CLAUDE.md`，不改动你原有的任何配置。覆盖脚本优先批处理、CLI↔界面混合路由、清晰的自治权限边界、按真实 `stderr` 排错、精简上下文与改动克制。
2. **按需 Skill + 零依赖工具箱（`skills/exec-iq/scripts/exec_iq.py`）**：Python 3.9+ 标准库零外部依赖；所有变更默认仅预览（加 `--apply` 执行）；严格区分退出码（`0` 通过、`2` 参数/分组缺失/碰撞/非幂等/计划漂移拦截、`3` 存在例外/断链/大小写不匹配或校验未通过）。

> **路径对不对，查文件；图片好不好看，开预览。**

---

## 一键安装

```bash
git clone https://github.com/Aviatorxx/exec-iq-skill.git
cd exec-iq-skill

# 1. 安全预览（不改任何文件）
./install.sh --with-rules --dry-run

# 2. 安装 Skill 到已验证目录（~/.agents/skills, ~/.gemini/config/skills, ~/.claude/skills, ~/.cursor/skills）
#    同时向 ~/.codex/AGENTS.md、~/.gemini/GEMINI.md、~/.claude/CLAUDE.md 写入带标记的常驻规则块
./install.sh --with-rules

# 如需英文版常驻规则：
./install.sh --with-rules --rule-lang en

# 3. 干净卸载（移除软链、隐藏目录归档副本、精准移除带标记的规则块）
./install.sh --with-rules --uninstall
```

> **提示**：Codex 官方读取 `~/.agents/skills`，默认不同时写入 `~/.codex/skills` 避免重复加载（如需可显式传 `--target codex`）。项目专属目录与备份规则可复制 [rules/project-AGENTS.md.template](./rules/project-AGENTS.md.template) 到仓库根目录作为 `AGENTS.md`。

---

## 内置零依赖命令行 (`scripts/exec_iq.py`)

```bash
CLI="skills/exec-iq/scripts/exec_iq.py"

# 1. 单次探查目录、中文/空格文件名与可用 CLI 工具
python3 "$CLI" probe ./notes --glob "*.md"

# 2. 批量替换
#    - 保留 CRLF/LF；保护围栏、4空格缩进与行内代码
#    - 自动拦截非幂等替换（如 images/ -> images/v2/），避免恢复时叠加成 images/v2/v2/
#    - 区分大小写校验标准、尖括号 <path>、引用式 [ref]:、HTML 与 Obsidian 链接
#    - 支持 SHA-256 计划锁 (--plan-out / --from-plan) 防预览到执行期间文件漂移
python3 "$CLI" replace ./notes --glob "*.md" \
  --find "images/" --replace "assets/" \
  --skip-code-blocks --verify-links --plan-out /tmp/rep.plan.json
python3 "$CLI" replace ./notes --glob "*.md" \
  --find "images/" --replace "assets/" \
  --skip-code-blocks --verify-links --from-plan /tmp/rep.plan.json --apply

# 3. 安全分组清理旧备份
#    - 强制显式 --group-regex 或 --single-group，拒绝静默混组删错
#    - 按文件名日期 + 同日自然序号排序（-17-10 > -17-2 > -17-full > -17）
#    - 自动预警 mtime 陷阱，支持 --trash 移入废纸篓可撤回
python3 "$CLI" prune ./backups --glob "*.zip" \
  --group-regex '^(?P<group>[a-zA-Z0-9_-]+)-\d{4}-\d{2}-\d{2}' \
  --protect-regex 'manual|archive' --keep 3 --trash

# 4. X 图文高频：批量重命名素材 + 单趟同步 Markdown 引用
#    - 两阶段临时名中转：1.png->2.png & 2.png->3.png 链式重命名绝不覆盖丢文件
#    - 整目标链接解析：01.png->cover.png 绝不误伤 101.png
python3 "$CLI" rename ./article/assets --docs-dir ./article --find "draft-" --replace "fig-"

# 5. X 图文发布前配图体检（像素尺寸、5:2 封面比例、断链/大小写不匹配、未引用冗余图）
python3 "$CLI" assets ./article --cover "*Cover*" --expect-ratio 5:2

# 6. 量化“增智”前后效果
#    - --variant unseen 生成 SKILL.md 示例之外的泛化测试集
#    - 解析 Codex、Claude Code（按 message.id 去重 + 含 cache token）与 Antigravity JSONL 日志
python3 "$CLI" bench init /tmp/bench-unseen --variant unseen
python3 "$CLI" bench verify /tmp/bench-unseen
python3 "$CLI" measure /path/to/before.jsonl /path/to/after.jsonl
```

---

## 运行完整测试

包含 17 项单元与回归测试（含 GitHub Actions Ubuntu + macOS × Python 3.9/3.11/3.13 CI）：

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT
