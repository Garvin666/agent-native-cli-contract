# CLI-Anything 的 Agent-Native 接口设计研究

- 日期：2026-12-05
- 对象：HKUDS/CLI-Anything（`github.com/HKUDS/CLI-Anything`，站点 `clianything.org`）
- 取源方式：`raw.githubusercontent.com` 主域在本机代理下超时（40s 只收到 41/82KB），改走 `api.github.com/contents`（base64）取到全文；已归档到 `refs/`（HARNESS.md blob sha `4fd881137c28`）
- 本地对照物：`<KB_ROOT>\30-产出\知识库管线设计-2026-10-18\kb.bat`、`<KB_ROOT>\60-技能库\skills.py`

---

## 一、一句话结论

CLI-Anything 的价值不在"自动生成 CLI"，而在于它把**「一个程序怎样才能被 Agent 可靠地使用」写成了可检验的硬规则**（自描述、全命令 JSON、内省命令、失败必响、幂等、无优雅降级）。这七条里，`kb.bat` 命中 2 条、`skills.py` 命中 4 条 —— 差距集中在**内省、JSON 覆盖面、无参自述、静默降级**四处。

## 二、它的主张

> Today's Software Serves Humans. Tomorrow's Users will be Agents.

CLI-Anything 的论证是：CLI 是 Agent 的通用接口，因为它同时满足四点 —— **structured & composable / self-describing / agent-first JSON / deterministic**。GUI 自动化（RPA、截屏点击）被判为不可用路径，理由是结果不确定、无法规模化。

方法论载体是 `cli-anything-plugin/HARNESS.md`（36 KB，本仓库归档件），面向"给 GUI 软件造 CLI"，但其中「Principles & Rules」一节是**与 GUI 无关的通用契约**，可直接搬到任何面向 Agent 的命令行工具上。

## 三、七阶段管线（原文）

`Analyze → Design → Implement → Plan Tests → Write Tests → Document → Publish`

对我们只有三段有借鉴价值：

| 阶段 | 原文要点 | 对本任务的意义 |
| --- | --- | --- |
| 2 Design | 交互模型二选一（stateful REPL / 一次性子命令），"**Both (recommended)**"；输出双模（人读表格 / `--json`） | `kb.bat` 与 `skills.py` 都只有一次性子命令，缺"无参即自述"这一档 |
| 6.5 SKILL.md | 生成随 CLI 一起分发的 `SKILL.md`，让 Agent **运行时**发现能力 | 两个 CLI 都没有配套 SKILL.md，能力只写在 46 KB 的 README 里（人读友好、Agent 不友好） |
| 7 Publish | `pip install -e .` 上 PATH，Agent 用 `which` 发现 | `kb.bat` 靠绝对路径调用，不可发现；这点**不照搬**（本地库不该上 PATH） |

## 四、可搬的硬规则（逐条原文 + 判据）

HARNESS.md「Principles & Rules」标注为 *non-negotiable*：

| # | 原文 | 判据（可机器检查） |
| --- | --- | --- |
| 1 | **JSON output mode** — Every command MUST support `--json` for machine parsing. | 每个子命令 `--json` 后 stdout 能被 `json.loads` 整体解析 |
| 2 | **Provide introspection** — `info`, `list`, `status` commands are critical for agents to understand current state before acting. | 存在一个不产生副作用的命令，一次调用返回"根路径/条目数/索引新鲜度/阈值" |
| 3 | **Fail loudly and clearly** — Agents need unambiguous error messages to self-correct. | 失败时 stderr 有具体原因 + 非 0 退出码；**不静默换实现** |
| 4 | **Be idempotent where possible** | 同输入连跑两次，除时间戳外产物一致 |
| 5 | **Self-describing with `--help`** — 自动文档，Agent 运行时发现 | `--help` 列出全部子命令；退出码语义写在 help 里 |
| 6 | **The real software is a hard dependency. Do NOT gracefully degrade.** | 依赖缺失时**报错并给安装指令**，不退回弱实现 |
| 7 | **Verify outputs programmatically** — "It ran without errors" is not sufficient. | 交付物按结构/魔数/字节校验，不靠"命令成功"推断 |

外加两条与状态有关的（原文在 Preview 小节，但语义通用）：

- **三层持久化**：`bundle_dir`（不可变快照）/ `session.json`（可变 head）/ `trajectory.json`（只追加历史）—— 三者职责不许混。
- **`status --json` 要"agent-cheap"**：给出紧凑摘要，让 Agent 不必读完整 trajectory 才知道当前状态。

> 这三层和知识库现有的 `_decisions.jsonl`（查过什么，含拒答）/ `_usage.jsonl`（真用了哪个）**结构同源**：都是"不可变历史 + 可变当前态"分离。`skills.py` 已经做对了这一条。

## 五、明确不搬的部分

| 项 | 为什么不搬 |
| --- | --- |
| 真实后端渲染（LibreOffice/Blender 那套） | 我们是纯 Python 零依赖，没有"渲染"环节；但"不许优雅降级"这条**要**搬 |
| Preview / preview-bundle 协议 | 无中间可视状态可预览 |
| REPL 作为默认行为 | 两个 CLI 都是被 Agent 一次性调用的，REPL 无收益；等价物是**无参打印自述卡片** |
| PEP 420 命名空间包 + PyPI | 本地库，不该进 PATH；`kb.bat` 的绝对路径反而是优点 |
| 1,436 条测试的规模 | 成本不匹配；搬"分层"（单测 / 真后端 E2E / 子进程）不搬"数量" |

## 六、迁移判据表（本文档的落地依据）

| 规则 | kb.bat 现状 | skills.py 现状 | 本轮动作 |
| --- | --- | --- | --- |
| 全命令 `--json` | 透传 kbpipe（已覆盖 7/12 子命令） | 3/10 子命令有 `--json` | skills.py 补齐剩余 7 个 |
| 内省命令 | **无** | **无**（`stat` 是台账统计，非状态） | 各加一个 `doctor` / `status` |
| 失败必响 | **静默三级回退**解释器 | 基本达标 | kb.bat 回退时打 WARN |
| 幂等 | 透传 | `index` 每次改 `generated_at` | ~~不改~~ → P4 已改（内容指纹相同则一字节不写） |
| 自描述 | 透传 `--help` | `--help` 无退出码契约 | 补 epilog |
| 无参行为 | argparse 报错 rc=2 | argparse 报错 rc=2 | 都改为自述卡片 rc=0 |
| 编码确定性 | 未处理（cp936 控制台 + UTF-8 输出） | 已 `reconfigure` | kb.bat 加代码页守卫 |

### 这张表的执行结果（2026-12-05 收口）

七条动作全部落地，逐条有机器判据：

| 动作 | 结果 | 判据 |
| --- | --- | --- |
| skills.py 补齐剩余 `--json` | 13/13 子命令全支持（原 3/10） | A1 / A3 / A12 |
| 各加一个内省命令 | `skills.py status`、`kb doctor` | A2 / A8 |
| kb.bat 回退时打 WARN | 解释器回退与能力表漂移都打 WARN 到 stderr，不静默 | A8 / A20 |
| 幂等 | P4 补做：`index` 内容指纹相同就不重写，`generated_at` 与 mtime 都不动 | A2 / A28 |
| 补 epilog 退出码契约 | `0/1/2` 写进 `--help` 与模块 docstring；P4 增补 `3=internal_error` | A5 / A6 / A32 |
| 无参改自述卡片 rc=0 | 两个 CLI 都是；带 `--json` 则返回目录 | A1 / A4 |
| kb.bat 代码页守卫 | `chcp 65001` + 退出还原；重定向后 UTF-8 可解析 | A10 |

**七条全部执行完毕（2026-12-05 P4 收口）。**

「幂等」这条最初是刻意留的例外：`index` 每次改 `generated_at`，`check` 只看 sha1，
业务语义上幂等、文件字节不幂等。当时的理由是「改它会影响既有的索引新鲜度判断」。

P4 把它补了，而且那个理由站不住：**新鲜度该看技能有没有变，不该看索引文件什么时候被摸过。**
改法是算内容指纹（`sort_keys` 后 sha1，排除 `generated_at`），指纹相同就不写——
`generated_at` 保留首次写入时刻，mtime 也不动。想让索引「看起来新」不是需求，
让 Agent 重试时拿到同样的字节才是。判据 A28（连跑两次 sha256 与 `mtime_ns` 都不变）。

## 七、出处

- `https://clianything.org/` —— 四主张、七阶段摘要、FAQ（"Every generated command supports a `--json` flag"）
- `refs/CLI-Anything-HARNESS.md` —— Principles & Rules 全文、三层持久化、测试分层
- `refs/CLI-Anything-SKILL.md.template` —— SKILL.md 契约字段（Installation / Command Groups / For AI Agents / Output Formats）
