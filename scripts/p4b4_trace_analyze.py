# -*- coding: utf-8 -*-
"""Phase 4-B4: 解析 55W trace（串联双电芯估算 2*vcell*|ibat| + USB 端）。"""
import re

R = r"<data-dir>"
lines = open(R + r"\p4b4_trace.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
rows = []
for l in lines:
    m = re.match(r"(\d\d:\d\d:\d\d) cap=(\S+) bv=(\S+) bi=(\S+) bt=(\S+) uv=(\S+) ui=(\S+)", l)
    if not m:
        continue
    ts, cap, bv, bi, bt, uv, ui = m.groups()
    eff = re.search(r"effective=(\S+) type=(\S+) v=(\d+)", l)
    mx = re.search(r"MAX_VOTER:\s+en=(\d) v=(\d+)", l)
    btv = re.search(r"BATT_TEMP_VOTER:\s+en=(\d) v=(\d+)", l)
    stv = re.search(r"STEP_VOTER:\s+en=(\d) v=(\d+)", l)
    rows.append((ts, int(cap), int(bv), int(bi), int(bt), int(uv), int(ui),
                 eff.group(3) if eff else "?", eff.group(1) if eff else "?",
                 mx.group(2) if mx else "?", btv.group(2) if btv else "?",
                 stv.group(2) if stv else "?"))
print("samples:", len(rows))
for r in rows:
    print("%s cap=%d bv=%.3f bi=%dmA bt=%d uv=%.2f ui=%.3fmA eff=%s(%s) MAX=%s BT=%s STEP=%s" % (
        r[0], r[1], r[2] / 1e6, r[3], r[4], r[5] / 1e6, r[6] / 1e3, r[7], r[8], r[9], r[10], r[11]))
neg = [r for r in rows if r[3] < 0]
if neg:
    b = min(neg, key=lambda r: r[3])
    print("peak_batt_charge_single=%.2fW at %s (bi=%dmA bv=%.3fV)" % (-b[3] * b[2] / 1e9, b[0], b[3], b[2] / 1e6))
    print("peak_batt_charge_dual=%.2fW (2*v*|i|)" % (-b[3] * b[2] * 2 / 1e9))
print("peak_uv=%.3fV" % (max(r[5] for r in rows) / 1e6))
print("peak_ui=%.3fmA" % (max(r[6] for r in rows) / 1e3))
print("peak_usb_p=%.2fW" % (max(r[5] * r[6] for r in rows) / 1e12))
