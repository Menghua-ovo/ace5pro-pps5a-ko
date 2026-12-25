# -*- coding: utf-8 -*-
"""找出取 oplus_pps_monitor_work 地址的指令（section symbol + addend 形式），并看它被存到哪个 chip 偏移。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
from elfutil import disasm

KO = "<data-dir>/assets/oplus_chg_v2.ko"
fe = FastElf(KO)
text = fe.sec_by_name[".text"]
tgt = 0xaf2e4  # oplus_pps_monitor_work
hits = []
for rname, arr in fe.relas.items():
    for (r_off, typ, sym, addend) in arr:
        sy = fe.syms[sym]
        if sy["shndx"] == text["i"] and sy["value"] + addend == tgt:
            hits.append((rname, r_off, typ))
print("hits:", len(hits))
for (rname, r_off, typ) in hits[:20]:
    secname = rname.replace(".rela", "", 1)
    f = fe.func_at(fe.sec_by_name[secname]["i"], r_off) if secname in fe.sec_by_name else None
    print("  %s @0x%06x type=%d func=%s" % (rname, r_off, typ, f["name"] if f else None))
# 反汇编命中的指令附近
data = text["data"]
for (rname, r_off, typ) in hits[:6]:
    secname = rname.replace(".rela", "", 1)
    if secname != ".text":
        continue
    f = fe.func_at(text["i"], r_off)
    print("--- ctx @0x%06x (%s)" % (r_off, f["name"] if f else "?"))
    for a in range(r_off - 12, r_off + 20, 4):
        if a < 0:
            continue
        w = struct.unpack_from("<I", data, a)[0]
        mn, ops, t = disasm(w, a)
        mark = " <=" if a == r_off else ""
        print("   0x%06x %-8s %-40s%s" % (a, mn, ops, mark))
