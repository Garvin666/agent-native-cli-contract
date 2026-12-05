# GitHub 同类方案调研与实现方向

- 日期：2026-12-05
- 取数方式：`api.github.com`（search / repos），星数为**当日 09:2x 快照**，只代表热度不代表质量
- 证据等级：**A = 读过原文文档**；**B = 只读仓库元数据（未读文档）**；**C = 引自上一轮归档**
- 关联：`01-CLI-Anything-Agent-Native设计研究.md`（本轮是它的横向扩展）

---

## 〇、结论先行

1. **没有现成轮子能直接替我们解决。** 生态里的项目分三类：把 API/MCP **包装成 CLI**（mcp2cli、mcpo）、**从零生成**新 CLI（CLI-Anything）、提供**技能发现层**（Agent Skills、AGENTS.md）。我们的形态是"已有两个本地零依赖 CLI，只加固接口"——这属于**接口契约问题**，不是工具生成问题，没有对口项目。
2. **最该抄的三样**：CLI-Anything 的硬规则（已抄，见 01）、Agent Skills 的 `SKILL.md` 发现层（**未抄**）、mcp2cli 的 `--list`/`--schema` 机器可读目录与 token 经济（**未抄**）。
3. **最不该抄的三样**：MCP server 化、pip/PATH 分发、REPL/daemon。理由见第四节。
4. **回头审计**：`kb.bat` 与 `skills.py` 的改造**已于 09:14/09:16 落盘**（均有 `.bak`）。按 12 条契约逐条实测，**7 条满足、4 条半满足、1 条未满足**（发现面）。所以本轮不是"动手前调研"，而是"动手后校准"。
5. **下一步只做 3 件 P0**，都是小改动、都有机器判据，见第六节。

---

## 一、调研范围与证据等级

| 证据 | 对象 |
| --- | --- |
| A（读文档） | CLI-Anything `HARNESS.md`（C，上一轮归档）、mcp2cli README、agent-browser README、anthropics/skills README、clig.dev 全文要点、MCP Tools 规范、agents.md、Anthropic《Writing effective tools for agents》 |
| B（仅元数据） | mcpo、openapi-mcp-server、openapi-mcp-generator、mcp-link、cli-mcp-server、win-cli-mcp-server、OfficeCLI |
| 规范站点 | agentskills.io（Agent Skills 标准）、clig.dev、agents.md、modelcontextprotocol.io |

> 说明：B 类只核对了定位、语言、活跃度，**没有读实现**，因此下文只写"它是什么"，不写"它怎么实现"。

---

## 二、全景表

| 项目 | 类别 | 语言 | ★（快照） | 一句话定位 | 证据 |
| --- | --- | --- | --- | --- | --- |
| [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything) | 方法论 + 生成器 | Python | 70,990 | 把任意 GUI 软件造成 Agent 可用的 CLI，附一份 non-negotiable 规则表 | A/C |
| [anthropics/skills](https://github.com/anthropics/skills) | 发现层标准 | Python/MD | 204,403 | Agent Skills 的官方实现与 `SKILL.md` 规范 | A |
| [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser) | Agent-first CLI | Rust | 55,526 | 给 Agent 用的浏览器 CLI：快照 + ref + 逐条命令 | A |
| [iOfficeAI/OfficeCLI](https://github.com/iOfficeAI/OfficeCLI) | Agent-first CLI | C# | 33,771 | 面向 Agent 的 Office 套件，单二进制、免装 Office | B |
| [open-webui/mcpo](https://github.com/open-webui/mcpo) | 桥接 | Python | 4,436 | MCP → OpenAPI 代理，让只认 OpenAPI 的客户端用上 MCP | B |
| [knowsuchagency/mcp2cli](https://github.com/knowsuchagency/mcp2cli) | 桥接（反向） | Python | 2,449 | 把 MCP / OpenAPI / GraphQL 在运行时变成 CLI，零代码生成 | A |
| [janwilmake/openapi-mcp-server](https://github.com/janwilmake/openapi-mcp-server) | 桥接 | TypeScript | 906 | 用简化语言让 Agent 读复杂 OpenAPI | B |
| [harsha-iiiv/openapi-mcp-generator](https://github.com/harsha-iiiv/openapi-mcp-generator) | 桥接 | TypeScript | 651 | OpenAPI → MCP server 代码生成 | B |
| [automation-ai-labs/mcp-link](https://github.com/automation-ai-labs/mcp-link) | 桥接 | Go | 625 | 任意 OpenAPI V3 → MCP server | B |
| [MladenSU/cli-mcp-server](https://github.com/MladenSU/cli-mcp-server) | 桥接（CLI→MCP） | Python | 177 | 把受控 shell 命令暴露成 MCP 工具，带安全策略 | B |
| [simon-ami/win-cli-mcp-server](https://github.com/simon-ami/win-cli-mcp-server) | 桥接（CLI→MCP） | JavaScript | 264 | Windows 下的安全命令行 MCP server | B |
| [cli-guidelines/cli-guidelines](https://github.com/cli-guidelines/cli-guidelines) | 规范 | Markdown | 未取 | clig.dev 的源仓库，UNIX 原则的现代化 | A |
| [modelcontextprotocol](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) | 协议规范 | — | 未取 | MCP Tools 契约：`name/title/description/inputSchema/outputSchema/annotations` | A |
| [agents.md](https://agents.md/) | 约定 | Markdown | 未取 | "给 Agent 的 README"，60k+ 仓库在用 | A |

---

## 三、分组详述

### 3.1 方法论 / 规范层（决定"什么算合格"，不提供代码）

#### CLI-Anything（A/C）

- **功能范围**：七阶段管线 `Analyze → Design → Implement → Plan Tests → Write Tests → Document → Publish`，主体是"给 GUI 软件造 CLI"。
- **技术选型**：Python 包 + `pip install -e .` + 真实后端（LibreOffice/Blender）做渲染校验。
- **设计思路**：把"程序怎样才能被 Agent 可靠使用"写成 *non-negotiable* 规则：全命令 `--json`、提供内省、失败必响、幂等、`--help` 自描述、不优雅降级、程序化验证输出。
- **可借鉴**：规则表本身（已完整搬入 01 文档第四节），以及"三层持久化"（不可变快照 / 可变 head / 只追加历史）。
- **差异**：它是**生成器**，我们是**加固既有 CLI**；它面向 GUI 软件，我们面向纯文本管线。它的 Publish 阶段（上 PATH）对我们是负分项。

#### clig.dev（A）

- **定位**：不是项目，是 CLI 设计指南；但它是"人类优先 + 可组合"的权威口径。
- **可直接引用的条文**：
  - stdout 放主输出与机读数据，stderr 放日志与错误；
  - 成功 0、失败非 0，并把非 0 映射到主要失败模式；
  - 无参数时给**精简帮助**（不是报错）；
  - 只在 TTY 下交互；提供 `--no-input`；非 TTY 禁用动画/颜色/分页器；
  - 子命令跨层一致（noun + verb），不做兜底子命令，不允许任意缩写；
  - 尽可能幂等、可续跑、crash-only、设超时。
- **可借鉴**：我们已满足"无参给卡片"与"stdout/stderr 分工"；**未满足**的是"非 TTY 检测"（我们本来就没颜色/动画，等价满足）与"错误消息重写为可操作"。
- **差异**：clig 假设工具主要给人用、顺带给机器用；我们的主用户是 Agent，所以"人类可读优先"要反过来——**机读优先，人读兜底**。

#### MCP Tools 规范（A）

- **契约字段**：`name` / `title` / `description` / `inputSchema`（JSON Schema）/ `outputSchema`（可选）/ `annotations`（可选，含只读提示等）。
- **结果模型**：`content[]`（非结构化）+ `structuredContent`（结构化）+ `isError`；协议错误与工具执行错误**分开**。
- **可借鉴**：
  1. `inputSchema/outputSchema` 是"机器可读命令目录"的标准形状——我们的 `commands --json` 可以直接照这个形状设计，将来要接 MCP 也不用重写；
  2. `annotations` 的"只读/破坏性"提示，等价于给命令标注副作用；
  3. `isError` 与协议错误分离，等价于我们的"业务失败 rc=1 / 用法失败 rc=2"。
- **差异**：MCP 是**跨进程协议**（JSON-RPC + 生命周期 + 客户端），我们只需借它的**描述结构**，不需要它的传输层。

#### Agent Skills / SKILL.md（A）

- **格式**：一个文件夹一个技能，`SKILL.md` 带 YAML frontmatter；**必填只有两个字段**：`name`、`description`；正文是给 Agent 的指令。
- **加载模型**：渐进披露——先只读 `name/description` 决定要不要加载，再读正文，再按需读附属文件。
- **可借鉴**：这正是我们缺的"发现面"。`kb.bat` 与 `skills.py` 的能力目前只写在 46 KB 的 README 里，Agent 不会去读；一份 60 行的 `SKILL.md` 放在 CLI 同目录，成本极低。
- **差异**：Agent Skills 是"给 Agent 的说明书"，不是"CLI 的接口"；它不解决 JSON 输出/退出码，只解决"Agent 怎么知道有这个工具"。

#### AGENTS.md（A）

- **约定**：仓库根放 `AGENTS.md`，作为"给 Agent 的 README"；支持嵌套，Agent 读目录树中**最近的一份**；60k+ 仓库采用。
- **可借鉴**：如果不想引入 `SKILL.md`，`AGENTS.md` 是更轻的等价物——尤其适合"一个目录里放多个 CLI"的场景。
- **差异**：AGENTS.md 面向"在这个仓库里写代码的 Agent"，我们面向"调用这个 CLI 的 Agent"；语义略偏，但格式可复用。

### 3.2 桥接层（把一种接口翻译成另一种）

#### mcp2cli（A，本轮最有信息量的一个）

- **功能范围**：`--spec` / `--mcp` / `--mcp-stdio` / `--graphql` 四种源，运行时把工具定义映射成子命令，**零代码生成**。
- **技术选型**：Python；MCP SDK `>=1.26,<3`；本地缓存 `~/.cache/mcp2cli/`（默认 1h TTL，本地文件 spec 不缓存）。
- **设计思路**：**用运行时内省替代代码生成**；一切为 token 经济服务。
- **可借鉴（四条，按价值排序）**：
  1. `--list` 给"token-cheap 的扁平视图"，`--schema TOOL` 给"精确 wire 契约"——**两层信息密度**，Agent 先看便宜的，需要时再要贵的；
  2. `--json` **强制有效 JSON、且优先级最高**（压过 `--raw`/`--toon`）；TTY 上 pretty、管道里 compact；
  3. `--search PATTERN` 按名称/描述搜命令，`--top N --compact` 进一步压 token；
  4. 密钥用 `env:` / `file:` 前缀，避免出现在进程列表——我们暂不涉及，但 `KB_PY` 这类变量可以借用同样的"来源标注"思路。
- **差异**：它是"从外部 spec 动态生成命令"，我们是"手写固定命令"；它的动态性带来缓存/会话/认证等一整套复杂度，我们**不需要**。但它的**输出分层**与**JSON 优先级**可以直接搬。
- **它的短板（我们不学）**：README 全文未提退出码约定——这恰是 clig.dev 与 CLI-Anything 都强调的，说明"热门项目也会漏"。

#### mcpo（B）

- **定位**：MCP → OpenAPI 代理，让 Open WebUI 这类只认 OpenAPI 的客户端消费 MCP server。
- **可借鉴**：几乎没有——它是"协议翻译"，我们是"进程内调用"。
- **差异**：引入 HTTP 层对本地单用户是纯开销。

#### OpenAPI → MCP 三件套（B）

`openapi-mcp-server`（简化语言读复杂 spec）、`openapi-mcp-generator`（生成 server 代码）、`mcp-link`（任意 V3 → MCP）。三者解决的是"已有 HTTP API，想给 Agent 用"。
**差异**：我们没有 HTTP API，也不打算造；**结论：整组不适用**，只借它们"把 schema 当一等公民"的态度。

#### CLI → MCP 两件套（B）

`cli-mcp-server`（受控 shell + 安全策略）、`win-cli-mcp-server`（Windows 版）。
**可借鉴**：它们把"允许执行哪些命令、参数如何校验"做成策略表——如果将来要让**别的 Agent 远程调用** `kb.bat`，这是现成路径。
**差异**：当前是**本机同进程调用**，加一层 MCP 只会增加故障面。**结论：现在不做，留作远程化的备选。**

### 3.3 Agent-first CLI 实现层（可直接抄交互）

#### agent-browser（A，最值得抄的交互设计）

- **功能范围**：浏览器自动化 CLI，`open / snapshot / click / get / close` 一条命令一步。
- **技术选型**：Rust 原生二进制；后台 daemon 通过 CDP 控制浏览器；每 `--session` 一个 daemon，空闲 1 小时退出。
- **设计思路（三条硬决策）**：
  1. **快照 + ref**：`snapshot` 返回紧凑文本，每个元素带 `@e1` 这样的 ref；Agent 对 ref 操作，再取快照确认。**ref 失效即报错，不猜**。
  2. **动作失败不撒谎**：目标隐藏/禁用/被遮挡时 click **直接失败**，不报成功。
  3. **技能随版本分发**：`agent-browser skills get core` 从 CLI 自身取"与当前版本匹配"的说明书；安装到 Agent 的只是一个**瘦 stub**，指向 `skills get core`——这样"说明书永远和 CLI 同版本"。
- **可借鉴**：第 3 条是解决"文档与实现漂移"的漂亮办法。我们可以先做**静态 SKILL.md**，若将来命令变动频繁，再升级为 `kb skill` / `skills.py skill` 自取。
- **差异**：它有 daemon 与浏览器状态，我们无状态；ref 模型对"检索结果"其实也适用（结果编号 + 后续 `pick`），我们已经有 `query_id` + 序号，方向一致。

#### OfficeCLI（B）

- **定位**：面向 Agent 的 Office 套件，单二进制、免装 Office、可读写 docx/xlsx/pptx。
- **可借鉴**：**单二进制 + 零外部依赖**的交付形态，与 `kb.bat` 的"零依赖 Python 包"同构；它把"Agent 是主用户"写进产品定位，而不是事后加 `--json`。
- **差异**：体量完全不同（C# 大工程 vs 两个脚本），只借定位不借实现。

#### 对照：`gh` / `docker` 的 `--json`

不是本轮新调研，但作为"字段选择式 JSON"的成熟参照：`gh pr list --json number,title --jq ...` 让调用方**选字段**，而不是整包返回。我们的 `list --json` 一次 5.3 KB（15 条），规模上去会线性膨胀——这是 P1 要补的。

---

## 四、与当前需求的差异（决定"搬不搬"）

| 维度 | 生态主流 | 我们的约束 | 判断 |
| --- | --- | --- | --- |
| 交付形态 | pip / npm / 单二进制上 PATH | 本地绝对路径调用，**不该进 PATH** | **不搬**；绝对路径是特性不是缺陷 |
| 接口协议 | MCP / OpenAPI / GraphQL | 直接进程调用，单用户 | **不搬协议**；只借 MCP 的 descriptor 结构 |
| 生成方式 | 从 spec 运行时生成命令 | 手写 11 + 12 个子命令 | **不搬 codegen**；规模不配 |
| 发现层 | `SKILL.md` / `AGENTS.md` / `skills get` | 目前只有 46 KB README | **搬**（P0） |
| 输出 | `--json` + pretty/compact + 字段选择 | 单行 JSON，整包返回 | **部分搬**（P1 加 `--fields`） |
| 安全标注 | MCP `annotations`（只读/破坏性） | 无标注，靠 help 文字 | **借形状**（P1 在 commands 里加 `side_effect`） |
| 规模假设 | 数百工具、分页、缓存、会话 | 11 命令 / 15 技能 | **不搬**分页/缓存/会话 |
| 状态 | daemon / session / 三层持久化 | 无守护进程；台账即历史 | **不搬 daemon**；三层持久化已在台账里等价实现 |

**一句话**：生态解决的是"**怎么把别的东西变成 Agent 能用的接口**"，我们解决的是"**怎么证明自己的接口对 Agent 是合格的**"。前者是生成问题，后者是契约与验收问题——所以能搬的是**契约条文与发现层**，不是框架。

---

## 五、回头审计：已落盘实现 vs 生态契约

> 前提：`kb.bat`（5,322 B，09:14）与 `skills.py`（73,458 B，09:16）已改完，`.bak-20261205-0915` 均在。以下为**实测**，不是推断。

| # | 契约 | 来源 | kb.bat | skills.py | 判定 |
| --- | --- | --- | --- | --- | --- |
| 1 | 全命令 `--json` | CLI-Anything #1 / clig | **7/12**（kbpipe 只有 ingest/search/pick/feedback/metrics/stats/eval 有） | 11/11 正常路径可解析；**用法错误例外**（见下） | 半满足 |
| 2 | 内省命令 | CLI-Anything #2 | `doctor` / `doctor --json` | `status` / `status --json`（无副作用） | **满足** |
| 3 | 失败必响 | CLI-Anything #3 | 回退打两条 `WARN` 到 stderr，rc 透传 | 错误走 stderr，rc=1/2 | **满足** |
| 4 | 不优雅降级 | CLI-Anything #6 | 仍会回退，但**广播**替代者 | n/a | 半满足（有意偏离：本地工具优先可用，但绝不静默） |
| 5 | `--help` 自描述 | CLI-Anything #5 | 透传 kbpipe help，**无退出码契约** | epilog 写明 0/1/2 与 `--json` 约定 | 半满足 |
| 6 | 无参自述 | clig "concise help" | 卡片，rc=0 | 卡片，rc=0 | **满足** |
| 7 | 编码确定性 | 本地坑 | `chcp 65001` + 还原；`stats --json` 重定向后 UTF-8 可解析（1,147 B） | `reconfigure` 到 UTF-8 | **满足** |
| 8 | 幂等 | CLI-Anything #4 | 透传 | `index` 每次改 `generated_at` | 已知例外（01 已记录，不改） |
| 9 | 发现面（SKILL/AGENTS） | Agent Skills / agents.md | **无** | **无** | **未满足** |
| 10 | 机器可读命令目录 | mcp2cli `--list` / MCP `tools/list` | 无（只有文本 help） | 无 | **未满足** |
| 11 | token 经济 | Anthropic tools / mcp2cli | n/a | `list --json` = 5,304 B（15 条），无字段选择 | 未满足（轻） |
| 12 | 副作用声明 | MCP `annotations` | n/a | `auto` 写台账（help 有"留痕"），无结构化标注 | 半满足 |

> ⚠ **这是审计当时的快照（09:2x），不是现状。** 上表里 4 项「未满足/半满足」已在后续五轮改造中闭合，对照如下 —— 保留原判定是为了让"审计发现了什么"可追溯，不是为了说明现在还没做：
>
> | 原判定 | 现状 | 证据 |
> | --- | --- | --- |
> | #9 发现面 未满足 | 已补两份 `SKILL.md`（落 CLI 同目录） | 03 第十一节决策① |
> | #10 机器可读命令目录 未满足 | `commands --json`（13 条，含 `side_effect` / `exit_codes`）+ `schema --all` | A1 / A3 / A23 / A26 |
> | #11 token 经济 未满足 | `--fields` 三档（359 B / 836 B / 2,606 B）、`--compact`、`commands` 去 `args`（7,527 → 3,823 B） | A13 / A21 / A24 / A26 |
> | #1 / #5 半满足 | 用法错误也出 JSON 信封；epilog 写明 0/1/2（P4 增补 3=internal_error） | A5 / A6 / A12 / A32 |
> | #12 副作用声明 半满足 | `commands` 每条带 `side_effect`（默认会不会写）+ `side_effect_opt_in`（加开关才会写）+ `supports_dry_run`；三个写命令均可 `--dry-run` | A3 / A27 / A33 |
>
> 仍未闭合的只剩 **#4**（不优雅降级 —— 本地工具优先可用但不静默，有意保留）。
> #8（`index` 改 `generated_at`）已在 P4 闭合：内容指纹相同就一字节不写，判据 A28。

### 关键实测证据

```
$ kb.bat doctor --json
{"home":"<KB_ROOT>\\30-产出\\知识库管线设计-2026-10-18\\","root":"<KB_ROOT>",
 "python":"<venv>\\Scripts\\python.exe","python_source":"venv",
 "python_exists":true,"kbpipe":"kbpipe 0.2.0","codepage":"936"}          # rc=0，可解析

$ set KB_PY=C:\nope\python.exe && kb.bat doctor
[kb] WARN "C:/nope/python.exe" not found (source=env), falling back to anaconda
[kb] WARN interpreter in use: C:\Users\<user>\anaconda3\python.exe (source=anaconda)
...                                                                     # 回退不静默

$ kb.bat stats --json > %TEMP%\kb_stats.json
bytes 1147 / utf8 ok / keys ['stats','consistency','vector']            # 代码页守卫生效

$ kb.bat verify --json
kbpipe: error: unrecognized arguments: --json                           # rc=2：kbpipe 侧缺口

$ skills.py status --json
{"ok": true, ..., "count": 15, "index": {"ok": true}, "ledgers": {"decision": 44, "usage": 24}}   # 510 B

$ skills.py show no-such-skill --json
{"id": "no-such-skill", "error": "not_found"}                           # rc=2，仍是 JSON

$ skills.py find x --json --k abc
skills: error: unrecognized arguments: --k abc                          # rc=2，stdout 无 JSON ← 契约洞
```

补充：`index / record / auto / harvest` 在**临时副本**上实测 `--json` 均可解析（`auto` 会写决策台账，故不在真库上跑）。

---

## 六、实现方向建议

> 📌 **本节是 09:3x 写的方向建议，不是最终实现。** 落地时的形状与这里的提案有 3 处出入，都以 `03` / `04` 为准：
>
> | 本节提案 | 实际落地 | 原因 |
> | --- | --- | --- |
> | `commands` 含 `args:[{name,required,type,default}]` | **删掉了**（P3） | 与 `schema` 的 `inputSchema` 是同一契约的两种不兼容表达 |
> | 条目数 == 11 | **13** | `commands` 自身计入 + P1 新增 `schema` |
> | P1 里 `--fields` 与 `--compact` 二选一 | **两个都做了** | 一个是 JSON 裁剪、一个是 grep 文本流，不冲突 |
>
> 保留原文是为了让"当初怎么想的"可追溯 —— 结论对不上不是文档坏了，是后来又学了东西。

### P0（本轮该做，3 项，均为小改动）

**P0-1 `skills.py commands --json`：机器可读命令目录**

- 形状直接对齐 MCP `tools/list`：`{name, summary, args:[{name, required, type, default}], json, exit, side_effect}`。
- 验收：`json.loads` 通过；条目数 == 11；`set(commands) == set(parser 子命令)`（脚本断言）；**不含时间戳，连跑两次逐字节一致**。
- 价值：Agent 一次调用拿到全貌，不必解析 argparse 的文本 help；也为将来 `--schema` 留位。

**P0-2 用法错误也出 JSON**

- 现状：`--json` 已给，但 argparse 在 `parse_args` 阶段就退出，stdout 为空——**这是"全命令 JSON"契约唯一的破口**。
- 做法：自定义 `ArgumentParser.error()`，扫描 `sys.argv` 是否含 `--json`；含则向 stdout 打 `{"ok":false,"error":"usage","message":...}` 并 `exit(2)`，不含则保持 argparse 原文到 stderr。
- 验收：`skills.py find x --json --k abc` → rc=2 **且** stdout 可 `json.loads`；人类模式 stderr 与旧版**逐字节一致**。

**P0-3 `kb.bat` 能力表 + 两份 `SKILL.md`**

- `kb doctor --json` 增加 `json_commands: {supported:[7], unsupported:[5]}`；对不支持的子命令，`kb.bat` 在转发前拦截 `--json`，直接报"该子命令无 --json，改用 `kb verify`（人类输出）或 `kb stats --json`"，而不是让 argparse 吐 usage。
- 两份 `SKILL.md`（`kb` / `skills` 各一，放 CLI 同目录）：何时用、三条命令、JSON 形状、退出码、不要做什么。参照 Agent Skills 的最小 frontmatter（`name` + `description`）。
- 验收：doctor JSON 有该字段且 supported+unsupported == 12；新 Agent 只读 `SKILL.md` 能完成一次 `kb search ... --json` 与 `skills.py auto ... --json`。

### P1（下一轮，收益明确但不紧急）

1. `--fields id,name,summary`（或 `--compact`）：`list --json` 从 5.3 KB 压到 < 2 KB；对齐 `gh --json` 的字段选择。
2. 错误消息可操作化：`not_found` 附 `difflib.get_close_matches` 近似 id + 下一步命令（Anthropic：错误要"teachable"）。
3. `--schema <command>`：输出该命令参数的 JSON Schema（MCP `inputSchema` 形状），可后置。

### P2 / 明确不做

| 项 | 不做的理由 |
| --- | --- |
| MCP server 化（cli-mcp-server 路线） | 本机同进程调用更短；引入 JSON-RPC/生命周期/客户端只会增加故障面。远程化时再启用 |
| pip / PATH 分发 | 本地库不该进 PATH；绝对路径是刻意的 |
| REPL / daemon | 一次性子命令已够；daemon 带来状态清理负担（agent-browser 有浏览器状态才需要） |
| TOON / 压缩编码 | 15 条技能规模下收益可忽略，先做字段选择 |
| 动态 codegen（mcp2cli 路线） | 命令是手写的、稳定的；动态生成反而让 `--help` 与实现更难对齐 |

### 排期与判据

| 优先级 | 项 | 改动面 | 机器判据 | 风险 |
| --- | --- | --- | --- | --- |
| P0-1 | `commands --json` | skills.py +60 行 | 3 条断言（可解析/条数/与 parser 一致） | 低 |
| P0-2 | usage 错误出 JSON | skills.py +15 行 | 2 条（JSON 可解析 + 人类输出逐字节不变） | 低 |
| P0-3 | kb 能力表 + SKILL.md ×2 | kb.bat +40 行、2 个 md | 3 条（字段存在/12 条覆盖/照做能跑通） | 中（能力表会漂移，需自检） |
| P1 | `--fields`、错误建议、`--schema` | skills.py +80 行 | list < 2 KB；not_found 含建议 | 低 |

---

## 七、出处

- https://github.com/HKUDS/CLI-Anything ｜ `cli-anything-plugin/HARNESS.md`（归档于 `refs/`）
- https://github.com/anthropics/skills ｜ https://agentskills.io
- https://github.com/vercel-labs/agent-browser ｜ https://agent-browser.dev
- https://github.com/knowsuchagency/mcp2cli ｜ https://pypi.org/project/mcp2cli/
- https://github.com/open-webui/mcpo
- https://github.com/janwilmake/openapi-mcp-server ｜ https://github.com/harsha-iiiv/openapi-mcp-generator ｜ https://github.com/automation-ai-labs/mcp-link
- https://github.com/MladenSU/cli-mcp-server ｜ https://github.com/simon-ami/win-cli-mcp-server
- https://github.com/iOfficeAI/OfficeCLI
- https://clig.dev ｜ https://github.com/cli-guidelines/cli-guidelines
- https://modelcontextprotocol.io/specification/2025-06-18/server/tools
- https://agents.md
- https://www.anthropic.com/engineering/writing-tools-for-agents

> 星数与活跃度为 2026-12-05 09:2x 的 API 快照；B 类项目未读实现，结论仅限定位层面。
