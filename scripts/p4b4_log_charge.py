# -*- coding: utf-8 -*-
"""Phase 4-B4 根因：dmesg [5635..5735] 充电内核日志过滤。"""
import re

R = r"<data-dir>"
lines = open(R + r"\dmesg_p4b4_after.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
pat_ts = re.compile(r"^\[\s*(\d+)\.(\d+)\]")
kw = re.compile(r"pps|cpa|pdo|apdo|cp_|voocphy|protect|exit|stop|err|target|ibus|ibat|curr|volt|votable", re.I)
sel = []
for l in lines:
    m = pat_ts.match(l)
    if not m:
        continue
    t = int(m.group(1))
    if 5635 <= t <= 5735 and kw.search(l):
        sel.append(l)
print("window_lines_selected", len(sel))
for l in sel[:400]:
    print(l[:230])
