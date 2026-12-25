import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
d = e.get_section_by_name(".BTF").data()
strings = d[24 + 339780:24 + 339780 + 419372]
p = 24; end = 24 + 339780
recs = []
while p + 12 <= end:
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
    recs.append((name_off, k, v, size_type))
# show neighborhoods for names containing 'buck_votable' etc under my base
base = 2495325
cnt = 0
for name_off, k, v, sz in recs:
    if name_off == 0 or name_off < base:
        continue
    o = name_off - base
    s = strings[o:o+40].split(b"\x00")[0]
    if b"buck_votable" in s or b"ufcs_config" in s or b"pps_normal_high" in s:
        print("name_off", name_off, "o", o, "text", repr(s))
        print("   context", repr(strings[max(0,o-6):o+50]))
        cnt += 1
        if cnt > 12: break
# distribution of name_off near base
import collections
above = sorted(x for x in (r[0] for r in recs) if x >= base)
print("above base count", len(above), "min", above[0], "max", above[-1], "span", above[-1]-above[0])
print("string section len", len(strings))
# how many name_off are in [base, base+len)
print("in module string range", sum(1 for x in above if x - base < len(strings)))
