#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""接口契约验收：A1–A26 + 一条阴性对照。

覆盖四段：
  A1–A12  P0：命令目录、错误信封、kb 能力表、人类输出零回退
  A13–A18 P1：--fields、not_found 建议、schema
  A19–A25 P2：degraded 布尔化、版本钉、--compact、schema --all、commands --fields
  A26     P3：commands 去掉 args（参数只从 schema 取）

用法：
    export SKILLS_PY=/path/to/skills.py
    export KB_DIR=/path/to/dir-with-kb.bat-and-kbpipe
    python verify/verify_contract.py

    可选 SKILLS_OLD 指向 P0 之前的 skills.py 快照（A6/A7 的逐字节对照要用）。

判据全部是"跑出来的"，不看代码推断。任何一条 FAIL 退出码为 1。
报告同时写到 verify/last_report.json，便于 04 文档引用。

⚠ 这是一套**本机验收夹具**，不是通用测试套件：它需要两个真实的 CLI 与历史
快照才能跑。缺夹具时脚本直接退出 2 并说明缺什么，**不会**降级成 SKIP 后
假装通过 —— "未检测"报成"通过"比不检测更糟。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PY = sys.executable


def _env(name: str):
    """读一个环境变量；空值当没设。刻意**不**内置本机默认路径。"""
    v = os.environ.get(name, "").strip()
    return Path(v) if v else None


SKILLS = _env("SKILLS_PY")          # 指向 skills.py
SKILLS_OLD = _env("SKILLS_OLD")     # 指向 P0 之前的 skills.py 快照（A6/A7 用）
KB_DIR = _env("KB_DIR")             # 含 kb.bat 与 kbpipe/ 的目录
KB = (KB_DIR / "kb.bat") if KB_DIR else None
OUT = Path(__file__).resolve().parent / "last_report.json"

results: list[dict] = []


def check(cid: str, desc: str, ok: bool, detail: str = "") -> None:
    results.append({"id": cid, "desc": desc, "ok": bool(ok), "detail": detail})


def run(args, cwd=None):
    r = subprocess.run([str(a) for a in args], cwd=str(cwd) if cwd else None,
                       capture_output=True)
    return r.returncode, r.stdout, r.stderr


def run_skills(args, script=None):
    return run([PY, script or SKILLS] + list(args))


def jload(b: bytes):
    return json.loads(b.decode("utf-8"))


def brief(b: bytes, n: int = 80) -> str:
    return b.decode("utf-8", "replace").strip().replace("\n", " ")[:n]


def main() -> int:
    # 夹具检查放最前：缺东西就明确拒绝，不降级成 SKIP 后假装通过。
    missing = []
    if SKILLS is None or not SKILLS.exists():
        missing.append("SKILLS_PY   指向 skills.py")
    if SKILLS_OLD is None or not SKILLS_OLD.exists():
        missing.append("SKILLS_OLD  指向 P0 之前的 skills.py 快照（A6/A7 的逐字节对照）")
    if KB is None or not KB.exists():
        missing.append("KB_DIR      含 kb.bat 与 kbpipe/ 的目录")
    if missing:
        print("缺验收夹具，拒绝运行（不降级为 SKIP —— 未检测不等于通过）：")
        for m in missing:
            print("  -", m)
        print("\n用法：")
        print("  export SKILLS_PY=/path/to/skills.py")
        print("  export SKILLS_OLD=/path/to/skills.py.bak-<ts>")
        print("  export KB_DIR=/path/to/dir-with-kb.bat")
        return 2

    # A1 目录可解析、13 条
    rc, out, err = run_skills(["commands", "--json"])
    try:
        cat = jload(out)
        names = [c["name"] for c in cat["commands"]]
        check("A1", "commands --json 可解析且 13 条",
              rc == 0 and len(names) == 13, "rc=%d names=%d" % (rc, len(names)))
    except Exception as exc:
        cat = None
        check("A1", "commands --json 可解析且 13 条", False, "parse: %s" % exc)

    # A2 连跑两次逐字节一致
    rc2, out2, _ = run_skills(["commands", "--json"])
    check("A2", "commands --json 连跑两次逐字节一致",
          rc == rc2 == 0 and out == out2, "%d vs %d bytes" % (len(out), len(out2)))

    # A3 自检全绿
    rc3, out3, _ = run_skills(["commands", "--json", "--verify"])
    try:
        d3 = jload(out3)
        checks = {c["name"]: c["ok"] for c in d3.get("checks", [])}
        check("A3", "commands --verify 四项全绿",
              rc3 == 0 and d3["ok"] and len(checks) == 4 and all(checks.values()),
              "rc=%d %s" % (rc3, json.dumps(checks, ensure_ascii=False)))
    except Exception as exc:
        check("A3", "commands --verify 四项全绿", False, "parse: %s" % exc)

    # A4 skills.py --json 与 commands --json 等价
    rc4, out4, _ = run_skills(["--json"])
    check("A4", "skills.py --json 等价于 commands --json",
          rc4 == 0 and out4 == out, "%d vs %d bytes" % (len(out4), len(out)))

    # A5 用法错误出 JSON
    rc5, out5, err5 = run_skills(["find", "x", "--json", "--k", "abc"])
    try:
        d5 = jload(out5)
        check("A5", "用法错误 --json 出错误信封",
              rc5 == 2 and d5.get("error") == "usage" and d5.get("schema") == "skills.error/v1",
              "rc=%d error=%s" % (rc5, d5.get("error")))
    except Exception as exc:
        check("A5", "用法错误 --json 出错误信封", False, "parse: %s; stderr=%s" % (exc, brief(err5)))

    # A6 人类模式用法错误：错误行与旧版一致（usage 块因新增命令而变，属预期）
    rc6a, out6a, err6a = run([PY, SKILLS_OLD, "find", "x", "--k", "abc"])
    rc6b, out6b, err6b = run([PY, SKILLS, "find", "x", "--k", "abc"])

    def last_line(b: bytes) -> str:
        lines = [x for x in b.decode("utf-8", "replace").splitlines() if x.strip()]
        return lines[-1] if lines else ""

    check("A6", "人类模式用法错误：错误行一致、stdout 为空",
          rc6a == rc6b == 2 and out6a == out6b == b""
          and last_line(err6a) == last_line(err6b),
          "rc=%d/%d msg_same=%s usage_bytes=%d/%d（usage 含命令表，预期变）"
          % (rc6a, rc6b, last_line(err6a) == last_line(err6b), len(err6a), len(err6b)))

    # A7 人类模式输出与旧版逐字节一致
    parity = []
    for cmd in (["list"], ["check"], ["stat"], ["harvest"]):
        ra = run([PY, SKILLS_OLD] + cmd)
        rb = run([PY, SKILLS] + cmd)
        same = ra[0] == rb[0] and ra[1] == rb[1] and ra[2] == rb[2]
        parity.append("%s:%s" % (cmd[0], "same" if same else "DIFF"))
    check("A7", "list/check/stat/harvest 人类输出逐字节一致",
          all("same" in p for p in parity), " ".join(parity))

    # A8 kb doctor --json 能力表
    rc8, out8, err8 = run(["cmd", "/c", KB, "doctor", "--json"], cwd=KB_DIR)
    try:
        d8 = jload(out8)
        jc = d8.get("json_commands", {})
        sup, uns = jc.get("supported", []), jc.get("unsupported", [])
        check("A8", "kb doctor --json 能力表 7+5=12",
              rc8 == 0 and len(sup) == 7 and len(uns) == 5
              and len(sup) + len(uns) == 12 and jc.get("stale") is False,
              "rc=%d sup=%d uns=%d stale=%s" % (rc8, len(sup), len(uns), jc.get("stale")))
    except Exception as exc:
        check("A8", "kb doctor --json 能力表 7+5=12", False, "parse: %s; out=%s" % (exc, brief(out8)))

    # A9 kb 拦截
    rc9, out9, err9 = run(["cmd", "/c", KB, "verify", "--json"], cwd=KB_DIR)
    try:
        d9 = jload(out9)
        check("A9", "kb verify --json 被拦截并出错误信封",
              rc9 == 2 and d9.get("error") == "json_unsupported",
              "rc=%d error=%s" % (rc9, d9.get("error")))
    except Exception as exc:
        check("A9", "kb verify --json 被拦截并出错误信封", False,
              "parse: %s; out=%s" % (exc, brief(out9)))

    # A10 kb stats --json 仍是合法 UTF-8 JSON
    rc10, out10, _ = run(["cmd", "/c", KB, "stats", "--json"], cwd=KB_DIR)
    try:
        d10 = jload(out10)
        check("A10", "kb stats --json 为合法 UTF-8 JSON",
              rc10 == 0 and "stats" in d10, "rc=%d bytes=%d" % (rc10, len(out10)))
    except Exception as exc:
        check("A10", "kb stats --json 为合法 UTF-8 JSON", False, "parse: %s" % exc)

    # A11 门禁未破
    rc11a, out11a, _ = run_skills(["check", "--json"])
    rc11b, out11b, _ = run_skills(["eval", "--json"])
    try:
        ok11 = (rc11a == 0 and jload(out11a)["ok"]
                and rc11b == 0 and jload(out11b)["ok"])
        check("A11", "check / eval 门禁仍 PASS", ok11,
              "check rc=%d eval rc=%d" % (rc11a, rc11b))
    except Exception as exc:
        check("A11", "check / eval 门禁仍 PASS", False, "parse: %s" % exc)

    # A12 全局 --json 在前也生效
    rc12a, out12a, _ = run_skills(["--json", "find", "x"])
    rc12b, out12b, _ = run_skills(["find", "x", "--json"])
    check("A12", "全局 --json 在子命令之前也生效",
          rc12a == rc12b == 0 and out12a == out12b,
          "rc=%d/%d %d/%d bytes" % (rc12a, rc12b, len(out12a), len(out12b)))

    # A13 --fields 裁剪：两条体积线（id,name <1KB；id,name,summary ≤2.7KB）
    rc0, out0, _ = run_skills(["list", "--json"])
    rc13a, out13a, _ = run_skills(["list", "--json", "--fields", "id,name"])
    rc13b, out13b, _ = run_skills(["list", "--json", "--fields", "id,name,summary"])
    try:
        d13 = jload(out13b)
        keys_ok = all(list(r) == ["id", "name", "summary"] for r in d13)
        cut = (1 - len(out13b) / len(out0)) * 100 if out0 else 0
        check("A13", "--fields 裁剪：id,name <1KB；id,name,summary ≤2.7KB",
              rc13a == rc13b == 0 and len(out13a) < 1024
              and len(out13b) <= 2700 and len(d13) == 15 and keys_ok,
              "全量=%dB id,name=%dB id,name,summary=%dB (-%.0f%%)"
              % (len(out0), len(out13a), len(out13b), cut))
    except Exception as exc:
        check("A13", "--fields 裁剪：id,name <1KB；id,name,summary ≤2.7KB",
              False, "parse: %s" % exc)

    # A14 未知字段必须报错
    rc14, out14, _ = run_skills(["list", "--json", "--fields", "id,bogus"])
    try:
        d14 = jload(out14)
        check("A14", "未知字段报 unknown_field",
              rc14 == 2 and d14.get("error") == "unknown_field",
              "rc=%d error=%s" % (rc14, d14.get("error")))
    except Exception as exc:
        check("A14", "未知字段报 unknown_field", False, "parse: %s" % exc)

    # A15 show 未找到给近似 id
    rc15, out15, _ = run_skills(["show", "kb-serch", "--json"])
    try:
        d15 = jload(out15)
        check("A15", "show 未找到给近似 id",
              rc15 == 2 and d15.get("error") == "not_found"
              and "kb-search" in d15.get("suggestions", []),
              "rc=%d sugg=%s" % (rc15, d15.get("suggestions")))
    except Exception as exc:
        check("A15", "show 未找到给近似 id", False, "parse: %s" % exc)

    # A16 schema 形状（MCP inputSchema）
    rc16, out16, _ = run_skills(["schema", "find", "--json"])
    try:
        d16 = jload(out16)
        sch = d16.get("inputSchema", {})
        check("A16", "schema find 给出 inputSchema",
              rc16 == 0 and sch.get("required") == ["query"]
              and "k" in sch.get("properties", {}) and "json" not in sch.get("properties", {}),
              "rc=%d props=%s" % (rc16, list(sch.get("properties", {}))))
    except Exception as exc:
        check("A16", "schema find 给出 inputSchema", False, "parse: %s" % exc)

    # A17 schema 未知命令给建议
    rc17, out17, _ = run_skills(["schema", "nosuch", "--json"])
    try:
        d17 = jload(out17)
        check("A17", "schema 未知命令报 unknown_command",
              rc17 == 2 and d17.get("error") == "unknown_command",
              "rc=%d sugg=%s" % (rc17, d17.get("suggestions")))
    except Exception as exc:
        check("A17", "schema 未知命令报 unknown_command", False, "parse: %s" % exc)

    # A18 --fields 不与 --json 同用必须报错
    rc18, out18, err18 = run_skills(["list", "--fields", "id"])
    check("A18", "--fields 缺 --json 时报用法错误",
          rc18 == 2 and out18 == b"" and b"--fields" in err18,
          "rc=%d stderr=%s" % (rc18, brief(err18, 50)))

    # ---------------- P2 ----------------

    # A19 degraded 必须是布尔（列表在 JS/TS 里 [] 是 truthy，会把健康读成降级）
    rc19, out19, _ = run([PY, "-m", "kbpipe", "search", "--json", "知识库检索", "-k", "2"],
                         cwd=KB_DIR)
    try:
        d19 = jload(out19)
        check("A19", "kb search --json 的 degraded 是 bool，原因另给 degraded_reasons[]",
              rc19 == 0 and isinstance(d19.get("degraded"), bool)
              and isinstance(d19.get("degraded_reasons"), list),
              "rc=%d degraded=%r(%s) reasons=%d"
              % (rc19, d19.get("degraded"), type(d19.get("degraded")).__name__,
                 len(d19.get("degraded_reasons") or [])))
    except Exception as exc:
        check("A19", "kb search --json 的 degraded 是 bool，原因另给 degraded_reasons[]",
              False, "parse: %s; out=%s" % (exc, brief(out19)))

    # A20 kb.bat 的版本钉必须与运行时一致，否则 stale 会误报（能力表说谎的前兆）
    rc20a, out20a, _ = run([PY, "-m", "kbpipe.cli", "--version"], cwd=KB_DIR)
    rc20b, out20b, _ = run(["cmd", "/c", KB, "doctor", "--json"], cwd=KB_DIR)
    try:
        ver = out20a.decode("utf-8", "replace").strip()
        jc20 = jload(out20b).get("json_commands", {})
        check("A20", "kb.bat 的 pinned_to 与 kbpipe 实际版本一致（stale=false）",
              rc20a == 0 and jc20.get("pinned_to") == ver and jc20.get("stale") is False,
              "runtime=%s pinned=%s stale=%s"
              % (ver, jc20.get("pinned_to"), jc20.get("stale")))
    except Exception as exc:
        check("A20", "kb.bat 的 pinned_to 与 kbpipe 实际版本一致（stale=false）",
              False, "parse: %s; out=%s" % (exc, brief(out20b)))

    # A21 --compact 一行一条、TAB 分隔、无表头
    rc21, out21, _ = run_skills(["list", "--compact"])
    lines21 = [x for x in out21.decode("utf-8", "replace").splitlines() if x]
    cols21 = {len(x.split("\t")) for x in lines21}
    check("A21", "list --compact 一行一条 TAB 分隔、无表头、15 条 4 列",
          rc21 == 0 and len(lines21) == 15 and cols21 == {4}
          and lines21[0].split("\t")[0] == "kb-search",
          "rc=%d lines=%d cols=%s first=%s"
          % (rc21, len(lines21), sorted(cols21),
             lines21[0].split("\t")[0] if lines21 else "-"))

    # A22 --compact 与 --json 互斥（不静默取一个）
    rc22, out22, err22 = run_skills(["list", "--compact", "--json"])
    try:
        d22 = jload(out22)
        check("A22", "--compact 与 --json 互斥并出 conflict 信封",
              rc22 == 2 and d22.get("error") == "conflict" and b"--compact" in err22,
              "rc=%d error=%s" % (rc22, d22.get("error")))
    except Exception as exc:
        check("A22", "--compact 与 --json 互斥并出 conflict 信封",
              False, "parse: %s; out=%s" % (exc, brief(out22)))

    # A23 schema --all 一次给全部；且比 commands --json 更小（args 在目录里是纯冗余）
    rc23, out23, _ = run_skills(["schema", "--all", "--json"])
    rc23b, out23b, _ = run_skills(["commands", "--json"])
    try:
        d23 = jload(out23)
        cmds23 = d23.get("commands", {})
        check("A23", "schema --all 给 13 条 inputSchema，且体积小于 commands --json",
              rc23 == 0 and len(cmds23) == 13
              and all("properties" in v for v in cmds23.values())
              and len(out23) < len(out23b),
              "rc=%d cmds=%d schema_all=%dB commands=%dB"
              % (rc23, len(cmds23), len(out23), len(out23b)))
    except Exception as exc:
        check("A23", "schema --all 给 13 条 inputSchema，且体积小于 commands --json",
              False, "parse: %s; out=%s" % (exc, brief(out23)))

    # A24 commands --fields 可丢掉 args（占目录 52% 体积）
    rc24, out24, _ = run_skills(["commands", "--json", "--fields", "name,summary,side_effect"])
    try:
        d24 = jload(out24)
        keys24 = {frozenset(c) for c in d24.get("commands", [])}
        check("A24", "commands --fields 裁剪生效且 <=2KB",
              rc24 == 0 and len(d24.get("commands", [])) == 13
              and keys24 == {frozenset({"name", "summary", "side_effect"})}
              and len(out24) <= 2048,
              "rc=%d rows=%d keys=%s bytes=%d"
              % (rc24, len(d24.get("commands", [])),
                 sorted(next(iter(keys24))) if keys24 else "-", len(out24)))
    except Exception as exc:
        check("A24", "commands --fields 裁剪生效且 <=2KB", False,
              "parse: %s; out=%s" % (exc, brief(out24)))

    # A25 schema 的两种误用都明确报错，不猜
    rc25a, out25a, _ = run_skills(["schema", "--json"])
    rc25b, out25b, _ = run_skills(["schema", "--all", "list", "--json"])
    try:
        e25a, e25b = jload(out25a).get("error"), jload(out25b).get("error")
        check("A25", "schema 无参报 usage、--all 带命令名报 conflict",
              rc25a == rc25b == 2 and e25a == "usage" and e25b == "conflict",
              "rc=%d/%d err=%s/%s" % (rc25a, rc25b, e25a, e25b))
    except Exception as exc:
        check("A25", "schema 无参报 usage、--all 带命令名报 conflict", False,
              "parse: %s; out=%s | %s" % (exc, brief(out25a), brief(out25b)))

    # A26 commands 不再带 args（v2.0.0）：参数只从 schema 取，避免两种表达
    rc26, out26, _ = run_skills(["commands", "--json"])
    rc26b, out26b, _ = run_skills(["schema", "--all", "--json"])
    try:
        d26 = jload(out26)
        keys26 = set()
        for c in d26.get("commands", []):
            keys26 |= set(c)
        sch26 = jload(out26b).get("commands", {})
        # 目录里没有 args，但每条命令的 schema 里有 properties —— 参数没丢，只是换了家
        check("A26", "commands 不含 args 且 <=4KB；参数仍可由 schema --all 取到",
              rc26 == 0 and "args" not in keys26 and len(out26) <= 4096
              and len(sch26) == len(d26.get("commands", []))
              and all("properties" in v for v in sch26.values()),
              "rc=%d keys=%s bytes=%d schema_cmds=%d"
              % (rc26, sorted(keys26), len(out26), len(sch26)))
    except Exception as exc:
        check("A26", "commands 不含 args 且 <=4KB；参数仍可由 schema --all 取到", False,
              "parse: %s; out=%s" % (exc, brief(out26)))

    # 阴性对照：删掉一条 COMMAND_META，自检必须红
    tmp = Path(tempfile.mkdtemp(prefix="skills_neg_"))
    try:
        src = SKILLS.read_text(encoding="utf-8")
        broken = re.sub(
            r'\n    "stat":\s+\{"side_effect": "none",\s+"exit_codes": \[0\]\},',
            "", src, count=1)
        if broken == src:
            check("N1", "阴性对照：删 meta 后自检必须红", False, "regex 未命中")
        else:
            p = tmp / "skills.py"
            p.write_text(broken, encoding="utf-8")
            rcn, outn, _ = run([PY, p, "commands", "--json", "--verify"])
            dn = jload(outn)
            meta_red = any(c["name"] == "meta_complete" and not c["ok"]
                           for c in dn.get("checks", []))
            check("N1", "阴性对照：删 meta 后自检必须红",
                  rcn == 1 and dn.get("ok") is False and meta_red,
                  "rc=%d ok=%s meta_red=%s" % (rcn, dn.get("ok"), meta_red))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    width = max(len(r["id"]) for r in results)
    for r in results:
        print("%-*s  %-4s  %-46s  %s" % (width, r["id"],
                                         "PASS" if r["ok"] else "FAIL",
                                         r["desc"], r["detail"]))
    passed = sum(1 for r in results if r["ok"])
    print("\n%d/%d PASS" % (passed, len(results)))
    OUT.write_text(json.dumps({"passed": passed, "total": len(results),
                               "results": results}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
