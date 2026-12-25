# -*- coding: utf-8 -*-
"""Phase 4-B2-2: 以 uptime 时间戳为界分析 dmesg（同一次启动，ring 已滚动）。"""
import re

R = r"<data-dir>"
a = open(R + r"\dmesg_p4b2_after.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
# 从模块加载时刻（第一条 pps55w_rw）起算
start = None
for i, l in enumerate(a):
    if "pps55w_rw" in l:
        start = i
        break
win = a[start:] if start is not None else []
print("after_lines", len(a), "module_first_idx", start, "window_lines", len(win))
pl = [l for l in win if "pps55w_rw" in l]
print("pps55w_rw lines in window:", len(pl))
for l in pl:
    print("  ", l[:160])
kw = ["Oops", "BUG:", "WARNING:", "Call trace:", "CFI failure", "kCFI", "KASAN", "Unable to handle kernel"]
for k in kw:
    print("keyword %-24s window=%d  whole=%d" % (k, sum(1 for l in win if k in l), sum(1 for l in a if k in l)))
print("avc_denied_module", sum(1 for l in a if "avc: denied" in l and "pps55w_rw" in l))
# restored 行
for l in pl:
    if "unloaded" in l:
        print("RESTORE_LINE:", l.strip())
