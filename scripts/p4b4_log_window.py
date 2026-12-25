# -*- coding: utf-8 -*-
"""Phase 4-B4: dmesg 增量（自本模块加载起）审计。"""
import re

R = r"<data-dir>"
a = open(R + r"\dmesg_p4b4_after.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
idx = None
for i, l in enumerate(a):
    if "pps55w_rw" in l:
        idx = i
        break
win = a[idx:] if idx is not None else a
pl = [l for l in win if "pps55w_rw" in l]
print("after_lines", len(a), "module_first_idx", idx, "window_lines", len(win))
print("pps55w_rw lines:", len(pl))
for l in pl:
    print("  ", l[:150])
kw = ["Oops", "BUG:", "WARNING:", "Call trace:", "CFI failure", "kCFI", "KASAN", "Unable to handle kernel"]
for k in kw:
    print("keyword %-24s %d" % (k, sum(1 for l in win if k in l)))
print("avc_denied_module", sum(1 for l in win if "avc: denied" in l and "pps55w" in l))
