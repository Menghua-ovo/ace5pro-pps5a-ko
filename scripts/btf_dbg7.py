import sys, os, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
d = e.get_section_by_name(".BTF").data()
strings = d[24 + 339780:24 + 339780 + 419372]
L = 2495350
# string starts
starts = set([0])
for i, c in enumerate(strings):
    if c == 0 and i + 1 < len(strings):
        starts.add(i + 1)
p = 24; end = 24 + 339780
hist = collections.Counter()
tot = 0
for _ in range(100000):
    if p + 12 > end: break
    name_off, info, size_type = struct.unpack_from("<III", d, p)
    p += 12
    k = (info >> 24) & 0x1F; v = info & 0xFFFF
    if k == 1: p += 4
    elif k == 3: p += 12
    elif k in (4, 5): p += 12 * v
    elif k == 6: p += 8 * v
    elif k == 13: p += 8 * v
    elif k == 14: p += 4
    elif k == 15: p += 12 * v
    elif k == 17: p += 4
    elif k == 19: p += 12 * v
    if name_off == 0: continue
    if name_off < L: continue
    o = name_off - L
    if o >= len(strings): continue
    # find back to NUL
    s = o
    while s > 0 and strings[s-1] != 0:
        s -= 1
    hist[o - s] += 1
    tot += 1
print("total module names", tot)
print("delta histogram", dict(sorted(hist.items())[:20]))
print("delta==0 fraction", hist[0] / tot)
