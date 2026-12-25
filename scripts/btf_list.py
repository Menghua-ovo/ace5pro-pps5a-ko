# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf

KO = "<data-dir>/assets/oplus_chg_v2.ko"
f = open(KO, "rb")
e = ELFFile(f)
data = e.get_section_by_name(".BTF").data()
b = Btf(data)
print("types:", len(b.types) - 1)
import collections
c = collections.Counter(b.kind_name(t) for t in b.types[1:])
print(dict(c))
print("== structs/unions matching ==")
for pat in ["pps", "cpa", "ufcs", "votable"]:
    print("--- pattern:", pat)
    for t in b.find(4, pat) + b.find(5, pat):
        print("   %-6s %-50s size=0x%x (%d)" % (b.kind_name(t), t["name"], t["size"], t["size"]))
print("== vars matching ==")
for pat in ["pps", "cpa", "ufcs", "votable", "chip"]:
    for t in b.find(14, pat):
        print("   var %-50s type=%s" % (t["name"], b.type_str(t["size"])))
print("== datasecs ==")
for t in b.find(15):
    print("   datasec %-40s vlen=%d" % (t["name"], t["vlen"]))
