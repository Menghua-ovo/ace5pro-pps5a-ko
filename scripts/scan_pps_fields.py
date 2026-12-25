# -*- coding: utf-8 -*-
"""列出 PPS 相关函数中对 chip->config / chip->limits 区间的直接 LDR/STR（无符号立即数）。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
sec = fe.sec_by_name[".text"]; data = sec["data"]; si = sec["i"]
lo, hi = 0x888, 0xa20
for f in fe.funcs:
    if "pps" not in f["name"]:
        continue
    base = f["value"]; end = base + f["size"]
    rows = []
    for addr in range(base, end, 4):
        w = struct.unpack_from("<I", data, addr)[0]
        if (w & 0x3B000000) != 0x39000000:
            continue
        sz = (w >> 30) & 3
        opc = (w >> 22) & 3
        off = ((w >> 10) & 0xFFF) << sz
        if lo <= off <= hi:
            kind = {0: "str", 1: "ldr", 2: "ldr?", 3: "ldrs"}[opc]
            rows.append((addr, kind, off, "w%d" % (w & 0x1F)))
    if rows:
        print("== %s (0x%x)" % (f["name"], base))
        for r in rows:
            print("   0x%06x %-4s [chip,#0x%x] %s" % r)
