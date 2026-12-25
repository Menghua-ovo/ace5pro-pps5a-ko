import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
d = e.get_section_by_name(".BTF").data()
strings = d[24 + 339780:24 + 339780 + 419372]
L = 2495325
symtab = e.get_section_by_name(".symtab")
fnames = set(s.name for s in symtab.iter_symbols() if s["st_info"]["type"] == "STT_FUNC")
onames = set(s.name for s in symtab.iter_symbols())
p = 24; end = 24 + 339780
n = hit = hit_raw = 0
bad_examples = []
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
    if k != 12 or name_off < L:
        continue
    o = name_off - L
    if o >= len(strings):
        continue
    n += 1
    raw = strings[o:strings.find(b"\x00", o)].decode("utf-8", "replace")
    s = o
    while s > 0 and strings[s-1] != 0:
        s -= 1
    rep = strings[s:strings.find(b"\x00", s)].decode("utf-8", "replace")
    if raw in fnames: hit_raw += 1
    if rep in fnames: hit += 1
    elif len(bad_examples) < 15:
        bad_examples.append((raw, rep))
print("FUNC entries", n, "raw match", hit_raw, "repaired match", hit)
print(bad_examples)
