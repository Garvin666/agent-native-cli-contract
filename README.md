# Agent-Native CLI 契约改造

> 把已有的命令行工具改造成 **Agent 能可靠调用**的接口，并用机器判据证明它合格。
>
> 一份可复现的审计方法 + 38 条跑出来的判据 + 5 个踩过的坑。

---

## 这份仓库解决什么问题

GitHub 上关于「让 Agent 用软件」的项目，基本分三类：

| 类型 | 代表 | 做的事 |
| --- | --- | --- |
| 把 API/MCP 包成 CLI | [mcp2cli](https://github.com/knowsuchagency/mcp2cli)、[mcpo](https://github.com/open-webui/mcpo) | 把别的东西变成 Agent 能调的形状 |
| 从零生成 CLI | [CLI-Anything](https://github.com/HKUDS/CLI-Anything) | 让 Agent 给 GUI 软件现造一个 CLI |
| 发现层 | [Agent Skills](https://agentskills.io)、[AGENTS.md](https://agents.md) | 告诉 Agent「有这么个工具」 |

**这三类都没有回答一个问题：怎么证明我自己写的那个 CLI，对 Agent 是合格的？**

不是「能不能跑」，是：Agent 拿到它，能不能在不读源码、不猜参数、不被假成功骗到的前提下用对。

这个仓库是那个问题的一个完整答案 —— 不是通用框架，是一次真实改造的全过程记录：审计 → 设计 → 落地 → 验收，含失败与返工。

---

## 目录

| 文件 | 内容 |
| --- | --- |
| [`01-CLI-Anything-Agent-Native设计研究.md`](01-CLI-Anything-Agent-Native设计研究.md) | 从 CLI-Anything 的 HARNESS 里提炼七条硬规则，逐条给判据，并划清「哪些该搬、哪些不该搬」 |
| [`02-GitHub同类方案调研与实现方向.md`](02-GitHub同类方案调研与实现方向.md) | 14 个同类项目的横向调研（8 份读原文）+ 差异表 + 拿 12 条契约回头审计自己已有实现 |
| [`03-P0接口加固设计方案.md`](03-P0接口加固设计方案.md) | 设计稿 v1.5：接口形状、兼容矩阵、验收清单、风险表，含四轮落地后的回填与两处破坏性变更的决策依据 |
| [`04-P0验收记录.md`](04-P0验收记录.md) | 验收记录：38/38 原始输出、五段关键证据、5 处「设计 vs 实现」偏差、2 次真实事故复盘、分档回滚命令 |
| [`verify/verify_contract.py`](verify/verify_contract.py) | 验收脚本：A1–A36 + 两条阴性对照 |
| [`verify/last_report.json`](verify/last_report.json) | 上述脚本最后一次运行的原始报告 |
| [`plan.yaml`](plan.yaml) | 任务计划与复盘沉淀（入口判定、越界授权、12 个步骤的状态） |
| [`refs/`](refs/) | 上游原文快照，见 [refs/README.md](refs/README.md) |

---

## 四个最值得看的结论

### 1. 有一条判据根本不可能成立，我改了判据而不是糊过去

设计时写的是「人类模式的用法错误输出，stderr 逐字节一致」。实测 160 → 212 字节，永远不可能相等 —— 因为 argparse 的 usage 块会列出**全部命令**，而这一轮新增了 `--json` 与 `commands`，它必然变长。

没有放宽成「差不多」。拆成两个可核对的对象：

- **错误行**（契约）必须一致
- **usage 块**（命令表快照）允许变化，单独记录字节数

```python
check("A6", "人类模式用法错误：错误行一致、stdout 为空",
      rc6a == rc6b == 2 and out6a == out6b == b""
      and last_line(err6a) == last_line(err6b),
      "rc=%d/%d msg_same=%s usage_bytes=%d/%d（usage 含命令表，预期变）" % ...)
```

### 2. 一个列表型的「降级标志」，在 JS 里会把健康读成故障

`kb search --json` 原本返回：

```json
"degraded": ["vector_unavailable:embedding 服务不可用…"]
```

`list[str]`。Python 里 `if result["degraded"]:` 恰好正确 —— 所以**本机自测永远暴露不了这个坑**。

但 `[]` 在 JavaScript/TypeScript 里是 **truthy**。用 JS 写的 Agent 拿到 `degraded: []`（健康）会判成「降级」，**判反**。

改成：

```json
"degraded": true,
"degraded_reasons": ["vector_unavailable:…"]
```

布尔做判据、列表做明细。这是本仓库唯一一处「判据必须能被跨语言检验」的教训。

> 顺带修掉一处文档谎言：`kb.SKILL.md` 当时写的是「非空**字符串**即降级」，连类型都写错了。**描述与实现不符，比字段类型本身更该修。**

### 3. 同一份契约的两种表达，比冗余更糟

`commands --json` 里原本带 `args`，`schema <cmd>` 给 `inputSchema`。两者描述同一件事，但形状互不兼容：

| | `commands[].args` | `schema` |
| --- | --- | --- |
| 结构 | 扁平数组 `[{kind, type, required, default, nargs, choices}]` | `{type, properties, required}` |
| 标准 | 本项目自创 | MCP `inputSchema` |
| 必填 | 每项一个布尔 | 顶层一个数组 |

Agent 学了一套再遇另一套得**重学**。这不是冗余，是两份打架的心智模型。

删掉 `args` 后：

```
commands --json        3,823 B   有哪些命令 / 副作用 / 退出码
schema --all --json    2,631 B   每个命令怎么传参（类型/必填/默认）
```

**精确契约比廉价目录还小** —— 这个反直觉的数字，正是「`args` 是纯冗余」的实证。

### 4. 改 A 打坏 B：门禁抓到了单测抓不到的错

给 `--fields` 加输出白名单时，常量取名 `LIST_FIELDS` —— 而 `check` 的 C3 规则**已有同名模块级常量**（frontmatter 列表型字段）。新定义在后，直接覆盖。

结果：`check` 对 15 个技能报 116 条「字段必须是列表」，门禁 rc=1，A7（人类输出一致）与 A11（门禁 PASS）同时判红。而报错信息（「字段类型不对」）离真因（「常量被换了」）很远。

改名 `LIST_OUTPUT_FIELDS` / `FIND_OUTPUT_FIELDS` 后复绿。教训：**在 2,000 行的单文件里新增模块级常量，先 grep 名字** —— Python 不会警告重复定义。

---

## 38 条判据长什么样

全部是跑出来的，不看代码推断。分五段：

| 段 | 判据 | 验的是什么 |
| --- | --- | --- |
| P0（A1–A12 + N1） | 命令目录可解析且幂等、`--verify` 四项自检、用法错误出 JSON 信封、**人类输出逐字节零回退**、包装器的能力表与版本钉一致、拦截不支持的 `--json`、**阴性对照** | 接口的形状与诚实 |
| P1（A13–A18） | `--fields` 三档体积线、未知字段报错、`not_found` 给近似 id、`schema` 形状 | 省 token 与可纠错 |
| P2（A19–A25） | `degraded` 是布尔、版本钉一致、`--compact` 列数固定、互斥报错、`schema --all`、`commands --fields` | 跨语言无歧义 |
| P3（A26） | `commands` 不含 `args`，参数仍可由 `schema` 取到 | 一份契约一个来源 |
| P4（A27–A36 + N2） | `--dry-run` 零落盘、`auto` 默认不写台账、`index` 连跑两次字节与 mtime 都不变、未预期异常出 JSON 信封（rc=3）、目录区分「能写/默认写」、错误信封认得出命令、`build_parser` 崩了也有信封、自述退出码与声明一致、**第二条阴性对照** | 敢不敢调 |

**两条阴性对照（N1/N2）是刻意留的**：删掉一条元数据、摘掉一个 `--dry-run`，自检**必须**判红。
N2 在 P4 落地当场就抓到了我自己写进去的一个 `KeyError` —— 判据不只该验「正常路径对」，
还得验「故意弄坏时必须红，且红在对的地方」。

---

## 如何复跑验收

`verify/verify_contract.py` 是一套**本机夹具**，不是通用测试套件 —— 它要两个真实的 CLI 与历史快照才能跑。缺夹具时脚本**直接退出 2 并说明缺什么**，不会降级成 SKIP 后假装通过（「未检测」报成「通过」比不检测更糟）。

```bash
export SKILLS_PY=/path/to/skills.py
export SKILLS_OLD=/path/to/skills.py.bak-<timestamp>   # P0 之前的快照，A6/A7 用
export KB_DIR=/path/to/dir-with-kb.bat
python verify/verify_contract.py
```

`last_report.json` 是最后一次真实运行的原始输出，可直接对照。

---

## 没有包含什么

**两个被改造的 CLI 的源码不在本仓库。** 它们是作者本机个人基础设施的一部分（一个知识库管线启动器、一个技能库检索 CLI），含大量个人目录结构与技能 id，不适合直接公开。

本仓库记录的是**方法与证据**：审计怎么做的、判据怎么设计的、哪条判据不成立、哪次改动打坏了别的功能、最终契约长什么样。如果你有一个自己的 CLI 想照着改，`01` + `03` + `04` 是可执行的三件套。

---

## 脱敏说明

原始记录里的本机绝对路径已替换为占位符，**其余内容未改动**：

| 占位符 | 原意 |
| --- | --- |
| `<KB_ROOT>` | 知识库根目录 |
| `<venv>` | Python 虚拟环境目录 |
| `C:\Users\<user>` | 用户目录 |

示例里刻意保留的假路径（`C:\nope\python.exe`，用来演示「解释器不存在时的回退」）未替换。

---

## 授权

本仓库正文与代码：[MIT](LICENSE)。

`refs/` 下两份上游原文快照来自 [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything)，**Apache-2.0**，署名与变更声明见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。
