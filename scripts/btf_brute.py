import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
d = e.get_section_by_name(".BTF").data()
hdr = 24
str_off = 339780
strings = d[hdr + str_off:hdr + str_off + 419372]
end = hdr + 339780


def valid_str(off):
    if off >= len(strings):
        return False
    e2 = strings.find(b"\x00", off)
    if e2 < 0:
        return False
    s = strings[off:e2]
    return all(32 <= c < 127 for c in s)


def try_parse(start):
    p = start
    kinds = []
    ok = 0
    bad = 0
    ids = []
    while p + 12 <= end:
        name_off, info, size_type = struct.unpack_from("<III", d, p)
        kind = (info >> 24) & 0x1F
        vlen = info & 0xFFFF
        p += 12
        if kind == 0 or kind > 19:
            bad += 1
            break
        if kind == 1:
            p += 4
        elif kind == 3:
            p += 12
        elif kind in (4, 5):
            p += 12 * vlen
        elif kind == 6:
            p += 8 * vlen
        elif kind == 13:
            p += 8 * vlen
        elif kind == 14:
            p += 4
        elif kind == 15:
            p += 12 * vlen
        elif kind == 17:
            p += 4
        elif kind == 19:
            p += 12 * vlen
        if p > end:
            bad += 1
            break
        if valid_str(name_off):
            ok += 1
        else:
            bad += 1
        kinds.append(kind)
        ids.append(size_type)
    return ok, bad, len(kinds), p, kinds


for start in range(20, 120):
    ok, bad, n, p, kinds = try_parse(start)
    if n > 100 and bad <= 2:
        print("start", start, "types", n, "ok", ok, "bad", bad, "end", p, "== end", end)
