# -*- coding: utf-8 -*-
"""Phase 4 全表核对：解析 raw/dt_pps_props.json 的 5A puc 曲线（third_strategy），按 PoC 逻辑判定命中。"""
import json, re

R = r"<data-dir>"
j = json.load(open(R + r"\dt_pps_props.json", encoding="utf-8"))
props = j["props"]
base = "soc/oplus,pps_charge/pps_charge_third_strategy/"
SOCS = ["strategy_soc_range_min", "strategy_soc_range_low", "strategy_soc_range_mid_low",
        "strategy_soc_range_mid", "strategy_soc_range_mid_high", "strategy_soc_range_high"]
TEMPS = ["strategy_temp_little_cold", "strategy_temp_cool", "strategy_temp_little_cool",
         "strategy_temp_little_cool_high", "strategy_temp_normal_low", "strategy_temp_normal_high",
         "strategy_temp_warm"]

idx = {}
for p in props:
    rel = p["rel"]
    if rel.startswith(base):
        idx[rel[len(base):]] = p["hex"]

total = 0
rows_all = []
for si, soc in enumerate(SOCS):
    for ti, t in enumerate(TEMPS):
        key = soc + "/" + t
        hx = idx.get(key)
        if not hx:
            continue
        n = len(hx) // 2 // 20
        for r in range(n):
            chunk = hx[r * 40:(r + 1) * 40]
            vbus = int(chunk[0:8], 16)
            vbat = int(chunk[8:16], 16)
            ibus = int(chunk[16:24], 16)
            flag = int(chunk[24:32], 16)
            tmo = int(chunk[32:40], 16)
            total += 1
            rows_all.append((si, ti, r, vbus, vbat, ibus, flag, tmo, soc, t))

print("total_rows(5A third_strategy, 6 soc x 7 temp) =", total)
print("per soc/temp row counts:")
for si, soc in enumerate(SOCS):
    cnt = [len(idx.get(soc + "/" + t, "")) // 40 for t in TEMPS]
    print("  si=%d %s rows=%s" % (si, soc, cnt))

def hit(si, vbus, vbat, ibus):
    seg = 5000 if si <= 3 else (4000 if si == 4 else 0)
    return (seg > 3000 and vbus == 11000 and 3800 <= vbat <= 4495 and ibus == 3000), seg

print("\n=== rows that PoC would hit (vbus==11000, 3800<=vbat<=4495, ibus==3000, si<=4) ===")
hits = [r for r in rows_all if hit(r[0], r[3], r[4], r[5])[0]]
for r in hits:
    print("  si=%d ti=%d row=%d vbus=%d vbat=%d ibus=%d -> target %d" % (
        r[0], r[1], r[2], r3 := r[3], r[4], r[5], hit(r[0], r[3], r[4], r[5])[1]))
print("hit_count =", len(hits))

print("\n=== potential missed: si==5 / vbat>4495 / ibus!=3000 with ibus>3000 ===")
for r in rows_all:
    si, ti, row, vbus, vbat, ibus = r[0], r[1], r[2], r[3], r[4], r[5]
    ok, seg = hit(si, vbus, vbat, ibus)
    if ok:
        continue
    if ibus > 3000 and vbus == 11000:
        reason = []
        if si == 5:
            reason.append("si==5")
        if vbat > 4495:
            reason.append("vbat>4495")
        if ibus != 3000:
            reason.append("ibus!=3000")
        print("  si=%d ti=%d row=%d vbus=%d vbat=%d ibus=%d  reason=%s" % (
            si, ti, row, vbus, vbat, ibus, ",".join(reason)))

print("\n=== all rows ibus distribution ===")
from collections import Counter
print(Counter(r[5] for r in rows_all))
print("\n=== vbat values distribution ===")
print(Counter(r[4] for r in rows_all))
