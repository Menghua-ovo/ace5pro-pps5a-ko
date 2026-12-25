# -*- coding: utf-8 -*-
"""Phase 3-B2: dmesg 增量分析（本地）。"""
import re

R = r"<data-dir>"


def rd(p):
    return open(p, encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()


b = rd(R + r"\dmesg_p3b2_before.txt")
a = rd(R + r"\dmesg_p3b2_after.txt")
idx = -1
for i in range(len(a) - 1, -1, -1):
    if a[i] == b[-1]:
        idx = i
        break
inc = a[idx + 1:] if idx >= 0 else a
print("baseline_lines", len(b), "after_lines", len(a), "matched_at", idx, "increment_lines", len(inc))
pl = [l for l in inc if "pps55w_ro_min" in l]
print("pps55w_ro_min lines in increment:", len(pl))
for l in pl:
    print("  ", l[:220])
kw = ["Oops", "BUG:", "WARNING:", "Call trace:", "CFI failure", "kCFI", "KASAN", "Unable to handle kernel"]
for k in kw:
    n = sum(1 for l in inc if k in l)
    print("keyword %-24s %d" % (k, n))
avc = [l for l in inc if "avc: denied" in l and "pps55w_ro" in l]
print("avc_denied_pps", len(avc))
print("whole_after_pps", sum(1 for l in a if "pps55w_ro_min" in l))
