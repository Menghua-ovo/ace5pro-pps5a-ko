import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
b = Btf(e.get_section_by_name(".BTF").data(), base_type_id=141765, base_str_off=2495350)
for i in range(141764+25, 141764+60):
    t = b.get(i)
    if not t: continue
    extra = ""
    if t["kind"] == 2:
        tg = b.get(t["size"])
        extra = "-> " + (b.kind_name(tg) + " " + tg["name"]) if tg else "-> BASE:%d" % t["size"]
    print("id", i, "seq", i - 141764, b.kind_name(t), repr(t["name"]), "size/type", t["size"], extra)
