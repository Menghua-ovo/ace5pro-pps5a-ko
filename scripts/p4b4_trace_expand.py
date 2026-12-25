# -*- coding: utf-8 -*-
"""Phase 4-B4 根因：展开 22:06:10–22:07:05 trace 全字段。"""
import re

R = r"<data-dir>"
lines = open(R + r"\p4b4_trace.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
print("total_lines", len(lines))
print("first_line_sample:", lines[0][:300] if lines else "")
print()

def g(l, pat, d="?"):
    m = re.search(pat, l)
    return m.group(1) if m else d

print("ts       ut  uv(V)  ui(mA)  bv(V)   bi(mA)  cap bt  MAX  BT   STEP LED  ADP  IC   eff")
for l in lines:
    ts = g(l, r"^(\d\d:\d\d:\d\d)")
    if not ("22:06:1" <= ts <= "22:07:05"):
        continue
    ut = g(l, r"ut=(\S*)")
    uv = g(l, r"uv=(\d+)")
    ui = g(l, r"ui=(-?\d+)")
    bv = g(l, r"bv=(\d+)")
    bi = g(l, r"bi=(-?\d+)")
    cap = g(l, r"cap=(\d+)")
    bt = g(l, r"bt=(\d+)")
    mx = g(l, r"MAX_VOTER:\s+en=(\d) v=(\d+)", None)
    mxv = g(l, r"MAX_VOTER:\s+en=\d v=(\d+)")
    btv = g(l, r"BATT_TEMP_VOTER:\s+en=\d v=(\d+)")
    stv = g(l, r"STEP_VOTER:\s+en=\d v=(\d+)")
    led = g(l, r"LED_ON_VOTER:\s+en=\d v=(\d+)")
    adp = g(l, r"ADAPTER_MAX_POWER:\s+en=\d v=(\d+)")
    ic = g(l, r"IC_VOTER:\s+en=\d v=(\d+)")
    eff = g(l, r"effective=(\S+) type=\S+ v=(\d+)", None)
    effv = g(l, r"effective=\S+ type=\S+ v=(\d+)")
    print("%s %-3s %6.3f %7.3f %6.3f %7d %3s %3s %5s %5s %5s %5s %5s %5s %5s  eff=%s" % (
        ts, ut or "-", int(uv) / 1e6 if uv.isdigit() else -1, int(ui) / 1e3 if ui.lstrip('-').isdigit() else -1,
        int(bv) / 1e6 if bv.isdigit() else -1, int(bi) if bi.lstrip('-').isdigit() else 0,
        cap, bt, mxv, btv, stv, led, adp, ic, effv, g(l, r"effective=(\S+) type=")))
