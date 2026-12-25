# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
b = Btf(e.get_section_by_name(".BTF").data())
st = b.find(4)
print("struct count", len(st))
for t in sorted(st, key=lambda x: -(x["size"] or 0))[:60]:
    print("0x%-6x %-50s vlen=%d" % (t["size"], t["name"] or "<anon>", t["vlen"]))
print("--- names with chg/oplus/charge")
for t in st:
    if any(k in (t["name"] or "").lower() for k in ["chg", "oplus", "charge", "batt", "vot"]):
        print("0x%-6x %-50s vlen=%d" % (t["size"], t["name"], t["vlen"]))
print("--- funcs with pps/cpa")
for t in b.find(12):
    if any(k in t["name"].lower() for k in ["pps", "cpa", "ufcs"]):
        print("  ", t["name"])
