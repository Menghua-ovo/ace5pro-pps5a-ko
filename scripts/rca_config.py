# -*- coding: utf-8 -*-
"""Phase 3-B RCA: 设备 raw/config.txt vs 内核树 .config ABI 对拍 + 实际编译标志。"""
import re

DEV = "<data-dir>/config.txt"
TREE = "<kernel-tree>/.config"
CMD = "<data-dir>/poc_ro/.pps55w_ro_probe.o.cmd"

KEYS = ["CONFIG_ARM64_BTI_KERNEL", "CONFIG_CC_HAS_BRANCH_PROT_PAC_RET_BTI",
        "CONFIG_ARM64_PTR_AUTH_KERNEL", "CONFIG_SHADOW_CALL_STACK", "CONFIG_DYNAMIC_SCS",
        "CONFIG_CFI_CLANG", "CONFIG_CFI_PERMISSIVE", "CONFIG_CFI_ICALL_NORMALIZE_INTEGERS",
        "CONFIG_KPROBES_ON_FTRACE", "CONFIG_FTRACE_MCOUNT_USE_PATCHABLE_FUNCTION_ENTRY",
        "CONFIG_DYNAMIC_FTRACE_WITH_ARGS", "CONFIG_LTO_CLANG_THIN", "CONFIG_LTO_CLANG_FULL",
        "CONFIG_UBSAN", "CONFIG_UBSAN_BOUNDS", "CONFIG_KUNIT", "CONFIG_MODULE_REL_CRCS"]


def parse(path):
    d = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.strip()
        m = re.match(r"(CONFIG_[A-Z0-9_]+)=(.*)", line)
        if m:
            d[m.group(1)] = m.group(2)
            continue
        m = re.match(r"# (CONFIG_[A-Z0-9_]+) is not set", line)
        if m:
            d[m.group(1)] = "not set"
    return d


dev = parse(DEV)
tree = parse(TREE)
print("%-58s %-22s %-22s %s" % ("config", "device", "tree", "diff"))
diff = 0
for k in KEYS:
    a = dev.get(k, "<absent>")
    b = tree.get(k, "<absent>")
    same = "SAME" if a == b else "**DIFF**"
    if a != b:
        diff += 1
    print("%-58s %-22s %-22s %s" % (k, a, b, same))
print("diff_count:", diff)

print("\n== compile flags from .pps55w_ro_probe.o.cmd ==")
txt = open(CMD, encoding="utf-8", errors="replace").read()
for pat in [r"-mbranch-protection=\S+", r"-fsanitize=\S+", r"-ffixed-x\d+", r"-mstack-protector-guard\S*",
            r"-fstack-protector\S*", r"-fcf-protection\S*", r"-fpatchable-function-entry\S*",
            r"-moutline-atomics", r"-mno-outline-atomics", r"--target=\S+"]:
    hits = sorted(set(re.findall(pat, txt)))
    print("%-28s %s" % (pat, " ".join(hits) if hits else "(none)"))
