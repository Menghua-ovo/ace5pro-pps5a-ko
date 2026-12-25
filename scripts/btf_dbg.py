import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
d = e.get_section_by_name(".BTF").data()
b = Btf(d)
print("strlen", len(b.strings), "first bytes", b.strings[:120])
print("total data", len(d))
# first 5 types raw
p = b.hdr_len
for i in range(5):
    name_off, info, st = struct.unpack_from("<III", d, p)
    print(i+1, "name_off", name_off, "info 0x%x" % info, "kind", (info >> 24) & 0x1f, "vlen", info & 0xffff, "size/type", st, "name", b.str(name_off)[:40])
    p += 12
