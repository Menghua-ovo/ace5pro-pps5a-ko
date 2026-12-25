import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
d = e.get_section_by_name(".BTF").data()
strings = d[24 + 339780:24 + 339780 + 419372]
base = 2914696 - 419372 + 1
print("candidate base", base)
# collect name_offs
p = 24; end = 24 + 339780
no = []; refs = []
while p + 12 <= end:
    name_off, info, size_type = struct.unpack_from("<III", d, p)
    p += 12
    k = (info >> 24) & 0x1F; v = info & 0xFFFF
    no.append((name_off, k, v))
    if k in (2, 8, 9, 10, 11, 12, 18):
        refs.append(size_type)
    elif k == 3:
        a = struct.unpack_from("<III", d, p); refs += [a[0], a[1]]; p += 12
    elif k in (4, 5):
        for i in range(v):
            m = struct.unpack_from("<III", d, p); refs.append(m[1]); p += 12
    elif k == 6:
        p += 8 * v
    elif k == 13:
        for i in range(v):
            a = struct.unpack_from("<II", d, p); refs.append(a[1]); p += 8
    elif k == 14:
        p += 4
    elif k == 15:
        for i in range(v):
            a = struct.unpack_from("<III", d, p); refs.append(a[0]); p += 12
    elif k == 17:
        p += 4
    elif k == 19:
        p += 12 * v
    elif k == 1:
        p += 4
print("types", len(no), "refs", len(refs), "max ref", max(refs))
# name validation with base
bad = 0
for name_off, k, v in no:
    if name_off == 0:
        continue
    if name_off < base:
        continue  # base string table
    o = name_off - base
    if o >= len(strings):
        bad += 1
        continue
    e2 = strings.find(b"\x00", o)
    s = strings[o:e2]
    if e2 < 0 or not all(32 <= c < 127 for c in s):
        bad += 1
print("bad module names with base:", bad)
# try base types count
N = len(no)
for cand in [max(refs) - N, 141766, 150000]:
    inrange = sum(1 for r in refs if 0 < r - cand <= N)
    print("cand", cand, "refs in module range", inrange, "/", len(refs))
