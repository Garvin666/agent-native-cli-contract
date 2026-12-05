#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P0 契约验收：A1–A12 + 一条阴性对照。

用法：
    python verify/verify_contract.py

判据全部是"跑出来的"，不看代码推断。任何一条 FAIL 退出码为 1。
报告同时写到 verify/last_report.json，便于 04 文档引用。
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PY = sys.executable
SKILLS = Path(r"E:\ChatGPT\知识库\60-技能库\skills.py")
SKILLS_OLD = SKILLS.parent / "skills.py.bak-20261205-0939"   # P0 之前的 1.1.0（含 status）
KB_DIR = Path(r"E:\ChatGPT\知识库\30-产出\知识库管线设计-2026-10-18")
KB = KB_DIR / "kb.bat"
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
