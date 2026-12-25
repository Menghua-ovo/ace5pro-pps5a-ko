# -*- coding: utf-8 -*-
"""Phase 4-B5: dmesg 审计（模块日志 + set_pps_config 峰值 + ibat 峰值）。"""
import re

R = r"<data-dir>"
a = open(R + r"\dmesg_p4b5_after.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
idx = next((i for i, l in enumerate(a) if "pps55w_rw" in l), None)
win = a[idx:] if idx is not None else a
pl = [l for l in win if "pps55w_rw" in l]
print("after_lines", len(a), "module_first_idx", idx, "window_lines", len(win))
print("pps55w_rw lines:", len(pl))
for l in pl:
    print("  ", l[:160])

cfg = []
ibat = []
for l in win:
    m = re.search(r"oplus_chg_set_pps_config:(\d+)mV-(\d+)mA", l)
    if m:
        cfg.append((int(m.group(1)), int(m.group(2)), l[:60]))
    m2 = re.search(r"ibat now :(-?\d+)", l)
    if m2:
        ibat.append((int(m2.group(1)), l[:60]))
print("set_pps_config samples:", len(cfg))
if cfg:
    vmax = max(cfg, key=lambda x: x[0])
    imax = max(cfg, key=lambda x: x[1])
    print("  max V:", vmax[0], "mV  (", vmax[2].strip(), ")")
    print("  max I:", imax[1], "mA  (", imax[2].strip(), ")")
    print("  last 5:", [(v, i) for v, i, _ in cfg[-5:]])
print("ibat samples:", len(ibat))
if ibat:
    mn = min(ibat, key=lambda x: x[0])
    print("  min ibat:", mn[0], "mA (", mn[1].strip(), ")")
kw = ["Oops", "BUG:", "WARNING:", "Call trace:", "CFI failure", "kCFI", "KASAN", "Unable to handle kernel"]
for k in kw:
    print("keyword %-24s %d" % (k, sum(1 for l in win if k in l)))
print("avc_denied_module", sum(1 for l in win if "avc: denied" in l and "pps55w" in l))
