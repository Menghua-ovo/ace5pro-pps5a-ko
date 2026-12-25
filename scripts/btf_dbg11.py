import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
d = e.get_section_by_name(".BTF").data()
strings = d[24 + 339780:24 + 339780 + 419372]
L = 2495325
for name in [b"oplus_mms", b"callback_list", b"static_update_interval", b"oplus_chg_pps", b"pps_ic"]:
    pos = []
    s = 0
    while True:
        i = strings.find(name + b"\x00", s)
        if i < 0: break
        pos.append(i)
        s = i + 1
    print(name, "positions", pos[:5])
# raw name_off for the struct at seq 36
p = 24; end = 24 + 339780
seq = 0
while p + 12 <= end:
    name_off, info, size_type = struct.unpack_from("<III", d, p)
    p += 12
    k = (info >> 24) & 0x1F; v = info & 0xFFFF
    seq += 1
    if seq == 36:
        print("seq36 kind", k, "name_off", name_off, "local", name_off - L, "size", size_type)
        o = name_off - L
        print("bytes at local:", repr(strings[max(0,o-30):o+40]))
    if k == 1: p += 4
    elif k == 3: p += 12
    elif k in (4, 5): p += 12 * v
    elif k == 6: p += 8 * v
    elif k == 13: p += 8 * v
    elif k == 14: p += 4
    elif k == 15: p += 12 * v
    elif k == 17: p += 4
    elif k == 19: p += 12 * v
