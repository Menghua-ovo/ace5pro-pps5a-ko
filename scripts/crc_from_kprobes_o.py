# -*- coding: utf-8 -*-
"""从 kernel/kprobes.o 的 __ksymtab*/__kcrctab* 提取 register_kprobe/unregister_kprobe 的 CRC。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile

OBJ = "<kernel-tree>/kernel/kprobes.o"
e = ELFFile(open(OBJ, "rb"))
for sec in e.iter_sections():
    if "ksymtab" in sec.name or "kcrctab" in sec.name:
        print("section", sec.name, sec["sh_size"], sec["sh_entsize"])

def read_str(sym_shndx, off):
    s = e.get_section(sym_shndx)
    d = s.data()
    end = d.find(b"\x00", off)
    return d[off:end].decode("utf-8", "replace")

for kt, ct in (("__ksymtab", "__kcrctab"), ("__ksymtab_gpl", "__kcrctab_gpl")):
    ks = e.get_section_by_name(kt)
    cs = e.get_section_by_name(ct)
    rs = e.get_section_by_name(".rela" + kt)
    if not (ks and cs and rs):
        print("missing", kt, ct, bool(rs))
        continue
    # 名字字段重定位：每个 entry 12 字节，+4 处是 name_offset
    names = {}
    for r in rs.iter_relocations():
        if r["r_offset"] % 12 == 4:
            sym = rs.get_section(r["r_info_sym"])
            idx = r["r_offset"] // 12
            names[idx] = read_str(sym["st_shndx"], sym["st_value"] + r["r_addend"])
    crcs = struct.unpack("<%dQ" % (cs["sh_size"] // 8), cs.data())
    for idx, nm in names.items():
        if nm in ("register_kprobe", "unregister_kprobe"):
            print("%-20s %s crc=0x%08x" % (nm, kt, crcs[idx] & 0xFFFFFFFF))
