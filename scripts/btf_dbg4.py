import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
d = e.get_section_by_name(".BTF").data()
b = Btf(d)
print("types parsed", len(b.types) - 1, "last id", len(b.types) - 1)
# check consumed bytes
import struct as st
p = 24
end = 24 + 339780
for t in b.types[1:]:
    p += 12
    k = t["kind"]; v = t["vlen"]
    if k == 1: p += 4
    elif k == 3: p += 12
    elif k in (4, 5): p += 12 * v
    elif k == 6: p += 8 * v
    elif k == 13: p += 8 * v
    elif k == 14: p += 4
    elif k == 15: p += 12 * v
    elif k == 17: p += 4
    elif k == 19: p += 12 * v
print("consumed to", p, "expected", end, "delta", p - end)
# name_off stats
offs = [st.unpack_from("<I", d, 24)[0]]
# recompute name_off list
p = 24
no = []
for t in b.types[1:]:
    no.append(st.unpack_from("<I", d, p)[0])
    p += 12
    k = t["kind"]; v = t["vlen"]
    if k == 1: p += 4
    elif k == 3: p += 12
    elif k in (4, 5): p += 12 * v
    elif k == 6: p += 8 * v
    elif k == 13: p += 8 * v
    elif k == 14: p += 4
    elif k == 15: p += 12 * v
    elif k == 17: p += 4
    elif k == 19: p += 12 * v
print("name_off max", max(no), "count>=419372", sum(1 for x in no if x >= 419372))
# member name validity
good = bad = 0
for t in b.types[1:]:
    if t["kind"] in (4, 5):
        for m in t["members"]:
            if m["name"] == "<bad>": bad += 1
            else: good += 1
print("member names good/bad", good, bad)
s = [t for t in b.types[1:] if t["kind"] == 4 and t["name"] == "sn_match_ops"]
for t in s:
    print(b.dump_struct(t))
