# -*- coding: utf-8 -*-
"""Phase 4-B2-2: 解析 rw trace（dry_run=0，两次 PPS 插拔）。"""
import re

R = r"<data-dir>"
lines = open(R + r"\p4b2_rw_trace.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
rows = []
for l in lines:
    m = re.match(r"(\d\d:\d\d:\d\d) cap=(\S+) bv=(\S+) bi=(\S+) bt=(\S+) uv=(\S+) ui=(\S+)", l)
    if not m:
        continue
    ts, cap, bv, bi, bt, uv, ui = m.groups()
    eff = re.search(r"effective=(\S+) type=(\S+) v=(\d+)", l)
    mx = re.search(r"MAX_VOTER:\s+en=(\d) v=(\d+)", l)
    st = re.search(r"stat=\[([^\]]*)\]", l)
    st1 = st.group(1).split()[:8] if st else []
    rows.append({
        "ts": ts, "cap": int(cap), "bv": int(bv), "bi": int(bi), "bt": int(bt),
        "uv": int(uv), "ui": int(ui),
        "eff": eff.group(3) if eff else "?", "eff_src": eff.group(1) if eff else "?",
        "maxv": mx.group(2) if mx else "?", "st": st1,
    })
print("samples:", len(rows))
for r in rows:
    print("%s cap=%d bv=%.3fV bi=%dmA bt=%d uv=%.2fV ui=%.3fmA eff=%s(%s) maxv=%s st=%s" % (
        r["ts"], r["cap"], r["bv"] / 1e6, r["bi"], r["bt"], r["uv"] / 1e6, r["ui"] / 1e3,
        r["eff"], r["eff_src"], r["maxv"], " ".join(r["st"])))
peak_uv = max(rows, key=lambda r: r["uv"])
peak_ui = max(rows, key=lambda r: r["ui"])
peak_p = max(rows, key=lambda r: r["uv"] * r["ui"])
print("peak_uv=%.3fV @%s" % (peak_uv["uv"] / 1e6, peak_uv["ts"]))
print("peak_ui=%.3fmA @%s" % (peak_ui["ui"] / 1e3, peak_ui["ts"]))
print("peak_power=%.2fW @%s (uv=%.2fV ui=%.3fmA)" % (
    peak_p["uv"] * peak_p["ui"] / 1e12, peak_p["ts"], peak_p["uv"] / 1e6, peak_p["ui"] / 1e3))
# 峰值功率段（uv*ui）前 5
top = sorted(rows, key=lambda r: r["uv"] * r["ui"], reverse=True)[:6]
for r in top:
    print("  top: %s uv=%.2fV ui=%.3fmA p=%.2fW eff=%s maxv=%s" % (
        r["ts"], r["uv"] / 1e6, r["ui"] / 1e3, r["uv"] * r["ui"] / 1e12, r["eff"], r["maxv"]))
