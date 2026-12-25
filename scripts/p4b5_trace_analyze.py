# -*- coding: utf-8 -*-
"""Phase 4-B5: trace 分析（同点计算 USB 与双电芯电池功率）。"""
import re

R = r"<data-dir>"
lines = open(R + r"\p4b5_trace.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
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
    rows.append({
        "ts": ts, "cap": int(cap), "bv": int(bv), "bi": int(bi), "bt": int(bt),
        "uv": int(uv), "ui": int(ui),
        "eff": eff.group(3) if eff else "?", "eff_src": eff.group(1) if eff else "?",
        "maxv": mx.group(2) if mx else "?", "btv": btv.group(2) if btv else "?",
        "stv": stv.group(2) if stv else "?",
    })
print("samples:", len(rows))
for r in rows:
    p_usb = r["uv"] * r["ui"] / 1e12
    p_batt = 2 * r["bv"] * abs(r["bi"]) / 1e9
    print("%s cap=%d bv=%.3f bi=%dmA uv=%.3fV ui=%.3fmA | USB=%.2fW BATT2S=%.2fW | eff=%s(%s) MAX=%s BT=%s STEP=%s" % (
        r["ts"], r["cap"], r["bv"] / 1e6, r["bi"], r["uv"] / 1e6, r["ui"] / 1e3,
        p_usb, p_batt, r["eff"], r["eff_src"], r["maxv"], r["btv"], r["stv"]))
pu = max(rows, key=lambda r: r["uv"] * r["ui"])
pb = max(rows, key=lambda r: abs(r["bi"]) * r["bv"])
print("PEAK USB  (same sample): %.2fW @%s uv=%.3fV ui=%.3fmA" % (
    pu["uv"] * pu["ui"] / 1e12, pu["ts"], pu["uv"] / 1e6, pu["ui"] / 1e3))
print("PEAK BATT (same sample): %.2fW (2S) @%s bv=%.3fV bi=%dmA" % (
    2 * pb["bv"] * abs(pb["bi"]) / 1e9, pb["ts"], pb["bv"] / 1e6, pb["bi"]))
print("max uv=%.3fV  max ui=%.3fmA  min bi=%dmA" % (
    max(r["uv"] for r in rows) / 1e6, max(r["ui"] for r in rows) / 1e3, min(r["bi"] for r in rows)))
