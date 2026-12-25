# -*- coding: utf-8 -*-
"""Phase 3-A 源码级 0 写指令审计（针对 pps55w_ro_probe.c）。"""
import re
import sys

SRC = r"<data-dir>\poc_ro\pps55w_ro_probe.c"
txt = open(SRC, encoding="utf-8").read()
lines = txt.splitlines()

checks = {
    "WRITE_ONCE": r"WRITE_ONCE\s*\(",
    "atomic_set(non-release)": r"atomic_set\s*\(",
    "copy_to_user": r"copy_to_user\s*\(",
    "copy_from_user": r"copy_from_user\s*\(",
    "probe_kernel_write": r"probe_kernel_write\s*\(",
    "strcpy/strncpy": r"str(n)?cpy\s*\(",
    "memmove": r"memmove\s*\(",
    "memset": r"memset\s*\(",
    "memcpy": r"memcpy\s*\(",
    "write_target_ptr (*p =)": r"\*\([^;=]*\)\s*=[^=]",
    "target_field_assign p->x=": r"\b(chip|cpa|votable|puc|rows)\s*(->|\[[^\]]*\])\s*=[^=]",
}
print("file:", SRC, "lines:", len(lines))
for name, pat in checks.items():
    hits = [(i + 1, l.strip()) for i, l in enumerate(lines) if re.search(pat, l)]
    print("== %-24s hits=%d" % (name, len(hits)))
    for ln, s in hits[:12]:
        print("   L%-4d %s" % (ln, s[:110]))
# 所有赋值的左值（启发式）：找出以 "=" 结尾的语句
print("== assignment LHS list ==")
for i, l in enumerate(lines):
    m = re.match(r"\s*([A-Za-z_][A-Za-z0-9_\.\->\[\]\* ]*?)\s*=[^=]", l)
    if m and "==" not in l:
        lhs = m.group(1).strip()
        if lhs and not lhs.startswith(("if", "for", "while", "return", "static", "int", "u32", "u64", "char", "const")):
            print("   L%-4d %s" % (i + 1, lhs[:80]))
