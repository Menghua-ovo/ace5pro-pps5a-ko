# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
b = Btf(e.get_section_by_name(".BTF").data(), base_type_id=141765, base_str_off=2495350)
print("types", len(b.types) - 1)
st = b.find(4) + b.find(5)
print("struct/union", len(st))
print("== names matching pps/cpa/ufcs/votable/chg ==")
for t in st:
    n = t["name"]
    if any(k in n.lower() for k in ["pps", "cpa", "ufcs", "votable", "oplus_chg", "charge"]):
        print("  %-6s id=%-7d %-46s size=0x%-5x vlen=%d" % (
            b.kind_name(t), t["id"], n, t["size"], t["vlen"]))
