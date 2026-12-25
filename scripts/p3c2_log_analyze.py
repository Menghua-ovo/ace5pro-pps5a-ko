# -*- coding: utf-8 -*-
"""Phase 3-C-2: dmesg 增量分析（本地）。"""
import sys

R = r"<data-dir>"
before = sys.argv[1]
after = sys.argv[2]
tag = sys.argv[3] if len(sys.argv) > 3 else "pps55w_ro_full"


def rd(p):
    return open(p, encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()


b = rd(R + "\\" + before)
a = rd(R + "\\" + after)
idx = -1
for i in range(len(a) - 1, -1, -1):
    if a[i] == b[-1]:
        idx = i
        break
inc = a[idx + 1:] if idx >= 0 else a
print("baseline_lines", len(b), "after_lines", len(a), "matched_at", idx, "increment_lines", len(inc))
pl = [l for l in inc if tag in l]
print(tag, "lines in increment:", len(pl))
for l in pl:
    print("  ", l[:200])
kw = ["Oops", "BUG:", "WARNING:", "Call trace:", "CFI failure", "kCFI", "KASAN", "Unable to handle kernel"]
for k in kw:
    print("keyword %-24s %d" % (k, sum(1 for l in inc if k in l)))
print("avc_denied_module", sum(1 for l in inc if "avc: denied" in l and tag in l))
