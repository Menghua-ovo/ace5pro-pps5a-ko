import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
b = Btf(e.get_section_by_name(".BTF").data())
for t in b.types[1:16]:
    print(t["id"], b.kind_name(t), repr(t["name"]), "size/type", t["size"], "vlen", t["vlen"], "raw", t["raw"][:4], "members", len(t["members"]))
print("--- how many name bad:", sum(1 for t in b.types[1:] if t["name"] == "<bad>"))
print("--- max id refs")
mx = 0
for t in b.types[1:]:
    for k in ("size",):
        if t["kind"] in (2, 8, 9, 10, 11, 12, 13, 18):
            mx = max(mx, t[k])
print("max", mx)
