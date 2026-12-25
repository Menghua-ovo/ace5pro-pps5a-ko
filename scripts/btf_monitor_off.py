# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
b = Btf(e.get_section_by_name(".BTF").data(), base_type_id=141765, base_str_off=2495350)
t = [x for x in b.find(4, "oplus_pps") if x["name"] == "oplus_pps"][0]
print("struct oplus_pps size=0x%x vlen=%d" % (t["size"], t["vlen"]))
for m in t["members"]:
    off = m["bitoff"] // 8
    if 0x100 <= off <= 0x230:
        print("  +0x%03x  name=%-24s type_id=%-6d type=%s" % (
            off, m["name"], m["type"], b.type_str(m["type"])))
