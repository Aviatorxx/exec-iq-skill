<h1 align="center">
  <img src="docs/assets/banner.svg" width="1120" alt="Exec-IQ — 让脚本去循环，让 Agent 处理例外">
</h1>

<p align="center">
  <a href="https://github.com/Aviatorxx/exec-iq-skill/actions/workflows/tests.yml"><img src="https://github.com/Aviatorxx/exec-iq-skill/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/Aviatorxx/exec-iq-skill/releases/latest"><img src="https://img.shields.io/github/v/release/Aviatorxx/exec-iq-skill?color=38bdf8&label=release" alt="Latest Release"></a>
  <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Agent%20Skills-SKILL.md-6366f1" alt="Agent Skills Spec"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B%20零第三方依赖-34d399" alt="Zero Dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-64748b" alt="MIT License"></a>
</p>

<p align="center">
  <strong>让脚本去循环，让 Agent 处理例外。</strong><br>
  面向 <strong>GPT-6.3 Astra（Codex）</strong>、<strong>Claude Opus 5.5 / Sonnet 5.5</strong>、<strong>Gemini 4（Antigravity）</strong>、<strong>DeepSeek-V4.1</strong>、<strong>Grok 4.7</strong> 与 <strong>Cursor</strong> 专项优化的跨平台 <code>SKILL.md</code>、约 220 tokens 超轻量常驻规则，以及零依赖 Python 安全工具箱。
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong> · <a href="#快速开始">快速开始</a> · <a href="#针对主流前沿模型的专项优化">多模型优化</a> · <a href="#为什么拆成两层">双层架构</a> · <a href="#直接这样吩咐-agent">用法示例</a> · <a href="#可选的零依赖工具箱">CLI 工具箱</a> · <a href="#用数据对比优化前后">前后量化</a>
</p>

---

## 快速开始

三行命令同时装好**按需 Skill** 与**超轻量常驻规则**（零 Node.js、零 `pip` 依赖）：

```bash
git clone https://github.com/Aviatorxx/exec-iq-skill.git
cd exec-iq-skill
./install.sh --with-rules
```

也可以通过通用 Agent Skills CLI 安装技能包：

```bash
npx skills add Aviatorxx/exec-iq-skill
```

<details>
<summary>更多安装选项（安全预览、英文规则、指定平台、干净卸载）</summary>

```bash
# 先预览所有软链和规则改动，不碰任何文件
./install.sh --with-rules --dry-run

# 使用英文版常驻规则（默认为中文原文实测版）
./install.sh --with-rules --rule-lang en

# 仅安装到指定平台（Codex 默认读取 ~/.agents/skills，无需重复安装到 ~/.codex/skills）
./install.sh --target agents,antigravity,claude,cursor --with-rules

# 干净卸载：移除软链、隐藏目录归档受管副本、精准移除 <!-- exec-iq:start/end --> 标记块，绝不碰你原本的规则
./install.sh --with-rules --uninstall
```

- **默认验证过的 Skill 路径**：`~/.agents/skills/exec-iq`（Codex / 通用）、`~/.gemini/config/skills/exec-iq`（Google Antigravity）、`~/.claude/skills/exec-iq`（Claude Code）、`~/.cursor/skills/exec-iq`（Cursor）。
- **常驻规则写入目标（`--with-rules`）**：`~/.codex/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.claude/CLAUDE.md`。
- **仓库级项目规范**：可复制 [`rules/project-AGENTS.md.template`](rules/project-AGENTS.md.template) 到你的项目根目录作为 `AGENTS.md`。

</details>

---

## 为什么拆成两层？

只装一个按需 Skill 往往太晚——等模型已经开始在访达里一个个点文件时，Skill 还没触发；反过来，如果把两千字操作手册全塞进 `AGENTS.md`，又会稀释上下文、拖慢日常推理。

`exec-iq` 把职责拆成两层，**普通任务几乎零开销，批量与工程任务自动提速且可核验**：

```mermaid
flowchart LR
    U["用户任务"] --> R["第一层：常驻微规则 (~220 tokens)<br/>AGENTS.md / GEMINI.md / CLAUDE.md"]
    R -->|"日常问答 / 单文件编辑"| N["原生推理<br/>(不触发 Skill，零负担)"]
    R -->|"批量改文件 / 清理备份 / 配图核验 / 点鼠标循环"| S["第二层：按需 SKILL.md<br/>(窄触发，不强迫套壳)"]
    S -->|"简单自定义批处理"| B["原生 Bash / Python"]
    S -->|"高风险 / 易踩坑场景"| C["可选 exec_iq.py<br/>(默认预览 · 护代码块 · 废纸篓 · 计划锁)"]
    B --> V["需要看视觉或交互？"]
    C --> V
    V -->|"是"| G["主动切到预览 / 界面<br/>核对完切回 CLI"]
    V -->|"否"| D["精炼统计 + 验证结果 + 例外 (file:line)"]
```

### 启用前后对比

| 常见翻车场景 | 未使用 `exec-iq` | 使用 `exec-iq` 之后 |
| :--- | :--- | :--- |
| **批量改 100 篇笔记配图路径** | 在访达里一个个点，或跑 100 轮单文件调用；误改代码示例、破坏 CRLF | 单次脚本或 `exec_iq.py replace`：**0.23 秒**完成，保护围栏/4空格缩进/行内代码，区分大小写核验 5 种链接 |
| **清理旧备份** | 按失真的 `mtime` 排序删错新备份，或把不同项目混进同一组误删 | 强制显式 `--group-regex` 分组、按文件名日期+同日自然序号排序，自动预警 `mtime` 冲突，支持 `--trash` 可撤回 |
| **中途接手已改了一半的任务** | 推倒重来，或对 `images/ → images/v2/` 重复叠加成 `images/v2/v2/` | 先读回磁盘现场跳过已完成文件；默认拦截非幂等替换，提示用负向前瞻正则 |
| **X / Markdown 图文发布前检查** | 手动改名漏改链接，或只看文件不看排版效果 | 代码两阶段安全改名 + `5:2` 封面尺寸与冗余图秒检（`3.55 ms`）；再切界面预览核对手机可读性与配色 |
| **前沿模型「降智 / 停顿」** | 沿用旧提示词每步停顿请示、整屏日志灌满上下文、顺手过度重构或盲目迎合 | 清晰本地自治边界、受阻主动换路、基于证据独立判断、大输出精炼摘要、简单问答不套固定模板 |

---

## 针对主流前沿模型的专项优化（2026 年 12 月最新实测文档对齐）

`exec-iq` 逐一对照各家截至 **2026 年 12 月** 的最新官方模型文档与开源 Agent 源码做了定向适配，彻底剔除过时旧模型的提示词残留（完整官方出处见 [`references/agent-profiles.md`](skills/exec-iq/references/agent-profiles.md)）：

| 模型家族 / Agent 平台 | 最新官方识别的核心痛点 | `exec-iq` 的针对性优化 |
| :--- | :--- | :--- |
| **OpenAI GPT-6.3 Astra**（`gpt-6.3-astra` / `Codex`） | Skill 描述过长会被 Codex 截断；同时装在 `~/.agents/skills` 与已弃用的 `~/.codex/skills` 会导致 `codex-rs` 命名冲突（`$exec-iq` 失效）；比前代更保守容易做完初版就停；宽泛风格/强制总结指令伤表现。 | **202 字符极窄 Skill 描述**、默认仅装 `~/.agents/skills` 杜绝重名冲突、CLI 辅助工具设为可选不束缚原生 Bash/Python；内置**受阻主动换路**、**替换交付物前确认**、**局部阻塞先完成其余部分**、**基于证据独立判断**，且简单轮次不套固定总结模板。 |
| **Anthropic Claude Opus 5.5 / Sonnet 5.5 / Fable 5.2**（`Claude Code`） | Opus 5.5 思考常开（默认 `medium` 即追平或超过 Opus 5 `high`）；旧式“请仔细思考 / 输出推理过程”反而拖慢响应甚至触发 `reasoning_extraction` 拒答；长任务容易只发一段“下一步打算做什么”的纯文本就提前 `end_turn` 停住。 | **零 CoT 催眠与零推理提取措辞**、**~10 行超轻 `CLAUDE.md` 块**、明确禁止“只宣布下一步却不执行”、保持系统前缀静态以保护 Prompt Cache 与保留思考块；用单次脚本 + 截断 JSON + `exec_iq.py assets` 配合其强视觉能力。 |
| **Google Gemini 4**（`Carbon` / `Neon` / `Hydrogen` 与 `3.5 Flash-Lite` / `Antigravity`） | 过大的常驻规则挤占 Antigravity 20k 规则预算；多余的工具调用拉高延迟；非瞬时错误下原地重试同一失败调用。 | 静态 ~220 tokens 规则写入 `~/.gemini/GEMINI.md`（仅占规则预算约 **1%**）+ 懒加载 `SKILL.md`；对齐 Google 官方 *Risk Assessment*（只读直跑、删除先预览/`--trash`）与 *Intelligent Persistence*（按真实 `stderr` 换策略），清晰划分 **CLI 查结构、预览看视觉**。 |
| **DeepSeek-V4.1-Flash-1214 与 V4-Pro**（`deepseek-flash`，2026-12-14 发布） | V4.1-Flash-1214 新增原生 Computer Use（支持 DeepSeek Harness、Codex `@computer` 与 `dsh` MCP）并强化并行工具调用（`Terminal-Bench 4.1`），若无路由边界容易用 GUI 点击挤占更快的程序化批处理。 | 精准契合 DeepSeek 官方推荐的 **PTC（Programmatic Tool Calling）模式** 与 `defer_loading` 延迟加载思路：确定性批处理走 Shell/Python/PTC，仅视觉与专属界面切 Computer Use。 |
| **xAI / SpaceXSI Grok 4.7**（`grok-4.7` / `Grok Build`）与 **Cursor** | 修改系统前缀会击穿 Responses API 的 `prompt_cache_key`（`x-grok-conv-id`）缓存；500K 上下文长循环里冗长工具输出会过早触发压缩。 | **不可变带标记常驻块**（`<!-- exec-iq:start/end -->`）确保仅追加历史的高缓存命中率；`exec_iq.py` 统一截断输出（`--max-list`）保持上下文清爽；内置即拷即用的 Cursor `.mdc` 规则。 |

---

## 直接这样吩咐 Agent

装好后，直接交代**目标目录与结果**，不用替它指定去点哪个界面：

- **批量改 Markdown 引用**：「把 `./notes` 下正文里的图片路径从 `images/` 改成 `assets/`，保留代码示例里的旧写法，区分大小写核对全部本地图片是否存在，拿不准的按 `文件:行号` 列出来。」
- **安全清理旧备份**：「清理 `./backups`，按 `blog` 和 `photos` 分组，以文件名里的 `YYYY-MM-DD` 为准每组留最新 3 份，手动归档全保留，先预览再把旧文件移到废纸篓。」
- **中途抢救点鼠标循环**：「接着当前磁盘进度做，跳过已经改好的文件，把剩下规则相同的合并成一次脚本批处理并核对结果。」
- **X 图文发布前体检**：「把 `./article/assets` 里的 `draft-*` 批量改成 `fig-*` 并同步 Markdown 引用，检查封面是不是 `5:2`、有没有断链或未引用的图，再打开预览看看手机端标题够不够醒目。」

---

## 可选的零依赖工具箱

原生 Bash / Python 始终是一等公民；当你需要内置防呆与核验能力时，可以直接调用 [`skills/exec-iq/scripts/exec_iq.py`](skills/exec-iq/scripts/exec_iq.py)。所有写入/删除命令默认仅预览（加 `--apply` 生效），退出码严格区分：`0` 干净通过、`2` 参数/分组缺失/碰撞/非幂等/计划漂移拦截、`3` 存在例外/断链/大小写不匹配或校验未通过。

| 子命令 | 用途 | 核心安全设计 |
| :--- | :--- | :--- |
| `probe` | 单次探查目录结构、特殊文件名与可用工具 | 自动预警中文/空格文件名；支持 `--skip-code-blocks` 过滤纯代码块命中 |
| `replace` | 批量文本 / Markdown 替换 | 保 CRLF/LF；护围栏、4空格缩进与行内代码；区分大小写核验 5 种链接；拦截非幂等叠加；支持 SHA-256 计划锁 |
| `prune` | 按分组留存清理旧备份 | 拒绝无分组静默混删；同日多份自然排序（`-17-10 > -17-2 > -17-full > -17`）；`mtime` 冲突预警；支持 `--trash` |
| `rename` | 批量改素材名 + 同步 Markdown 引用 | 全量两阶段临时名中转带回滚（`1→2, 2→3` 链式改名绝不覆盖丢图）；单趟整目标解析（`01.png` 绝不误伤 `101.png`） |
| `assets` | 图文发布前配图体检 | 纯 Python/`sips` 像素尺寸、封面比例校验（如 `5:2`）、断链/大小写不匹配与未引用冗余图检测 |
| `bench` | 基准测试集生成与自动验收 | `--variant unseen` 泛化测试集；`.exec-iq-bench-fixture` 标记保护防止 `--force` 误删真实目录 |
| `measure` | 真实会话日志效率对比 | 自动解析 Codex、Claude Code（按 `message.id` 去重 + 含缓存 Token）与 Antigravity JSONL 日志 |
| `snippet` | 导出超轻量常驻规则块 | 支持 `zh` / `en` / `bilingual`、`--marked` 与 Cursor `.mdc` 格式 |

<details>
<summary>常用命令行示例（复制即用）</summary>

```bash
CLI="skills/exec-iq/scripts/exec_iq.py"

# 1. 保护代码块 + 计划锁 + 区分大小写链接校验的批量替换
python3 "$CLI" replace ./notes --glob "*.md" \
  --find "images/" --replace "assets/" \
  --skip-code-blocks --verify-links --plan-out /tmp/rep.plan.json
python3 "$CLI" replace ./notes --glob "*.md" \
  --find "images/" --replace "assets/" \
  --skip-code-blocks --verify-links --from-plan /tmp/rep.plan.json --apply

# 2. 按分组与文件名日期清理旧备份并移入废纸篓（默认仅预览，确认后加 --apply）
python3 "$CLI" prune ./backups --glob "*.zip" \
  --group-regex '^(?P<group>[a-zA-Z0-9_-]+)-\d{4}-\d{2}-\d{2}' \
  --protect-regex 'manual|archive' --keep 3 --trash

# 3. 链式安全的批量改名 + 单趟同步 Markdown 引用
python3 "$CLI" rename ./article/assets --docs-dir ./article --map ./rename_map.json --apply

# 4. X 图文配图发布前体检（5:2 封面、断链、大小写、未引用图）
python3 "$CLI" assets ./article --cover "*Cover*" --expect-ratio 5:2
```

</details>

---

## 用数据对比优化前后

不用凭感觉判断“到底有没有变聪明”——用未在 `SKILL.md` 示例中出现过的 **泛化测试集** 跑一遍前后对比，再直接解析真实会话日志：

```bash
CLI="skills/exec-iq/scripts/exec_iq.py"

# 1. 生成两份完全一致的泛化测试目录（docs-80 + archives-14）
python3 "$CLI" bench init /tmp/bench-before --variant unseen
python3 "$CLI" bench init /tmp/bench-after --variant unseen

# 2. 在相同模型和推理设置下分别运行，自动验收终态
python3 "$CLI" bench verify /tmp/bench-before
python3 "$CLI" bench verify /tmp/bench-after

# 3. 直接对比 Codex / Claude Code / Antigravity 会话日志的工具调用、同类连击与耗时
python3 "$CLI" measure /path/to/before.jsonl /path/to/after.jsonl
```

---

## 研究依据与安全保障

- **研究与实证基础**：结合实测数据与前沿文献——*CodeAct*（ICML 2024）、*CoAct-1*（ICLR 2026）、*Screenshots or Tools?*（`arXiv:2608.03327`）、Anthropic Advanced Tool Use / PTC，以及 OpenAI GPT-6.3 Astra 与 Computer Use 指南。详见 [`references/research-basis.md`](skills/exec-iq/references/research-basis.md)。
- **安全与跨平台 CI**：纯离线、零外部依赖，17 项单元与回归测试在 **Ubuntu（Python 3.11–3.13）** 与 **macOS（Python 3.9–3.13）** 全绿通过。详见 [`SECURITY.md`](SECURITY.md)。

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT
