import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
b = Btf(e.get_section_by_name(".BTF").data(), base_type_id=141765, base_str_off=2495350)
t = [x for x in b.find(4, "pps_ic") if x["name"] == "pps_ic"][0]
print("id", t["id"], "size", hex(t["size"]), "vlen", t["vlen"])
for m in t["members"][:12]:
    raw = m["type"]
    tt = b.get(raw)
    print("+0x%03x %-28s type_id=%d -> %s | base-relative id=%d -> %s" % (
        m["bitoff"] // 8, m["name"], raw,
        (b.kind_name(tt) + " " + tt["name"]) if tt else "BASE",
        raw - 141764,
        b.kind_name(b.types[raw - 141764]) if 0 < raw - 141764 < len(b.types) else "-"))
print("types around base boundary:")
for i in list(range(1, 6)) + list(range(141760, 141770)):
    tt = b.get(i)
    print("  id", i, b.kind_name(tt) if tt else "BASE", repr(tt["name"]) if tt else "", "size", tt["size"] if tt else "")
