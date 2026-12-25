# -*- coding: utf-8 -*-
"""Phase 4-B2-1: 解析 3A dry_run 采样 trace。"""
import re

R = r"<data-dir>"
lines = open(R + r"\p4b2_dry_trace.txt", encoding="utf-8", errors="replace").read().replace("\r", "").splitlines()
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
    rows.append((ts, int(cap), int(bv), int(bi), int(bt), int(uv), int(ui),
                 eff.groups() if eff else None, mx.groups() if mx else None, st1))
print("samples:", len(rows))
for r in rows:
    ts, cap, bv, bi, bt, uv, ui, eff, mx, st1 = r
    print("%s cap=%d bv=%.3fV bi=%dmA uv=%.2fV ui=%.3fmA eff=%s maxv=%s stat1=%s" % (
        ts, cap, bv / 1e6, bi, uv / 1e6, ui / 1e3,
        (eff[2] if eff else "?"), (mx[1] if mx else "?"), " ".join(st1)))
mv = max(r[5] for r in rows)
mi = max(r[6] for r in rows)
mp = max(r[5] * r[6] / 1e12 for r in rows)
print("peak_uv=%.3fV peak_ui=%.3fmA peak_power=%.2fW" % (mv / 1e6, mi / 1e3, mp))
