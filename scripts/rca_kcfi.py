# -*- coding: utf-8 -*-
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
KOS = {
    "probe": "<data-dir>/poc_ro/pps55w_ro_probe.ko",
    "pps_core": "<data-dir>/assets/pps_core.ko",
    "oplus_chg_v2": "<data-dir>/assets/oplus_chg_v2.ko",
}
for tag, path in KOS.items():
    e = ELFFile(open(path, "rb"))
    symtab = e.get_section_by_name(".symtab")
    for s in symtab.iter_symbols():
        if s.name == "init_module":
            sec = e.get_section(s["st_shndx"])
            off = s["st_value"] - sec["sh_addr"]
            d = sec.data()
            pre = struct.unpack_from("<I", d, off - 4)[0]
            first = struct.unpack_from("<I", d, off)[0]
            print("%-12s init_module@0x%x  typeid(before)=0x%08x  first_insn=0x%08x" % (tag, s["st_value"], pre, first))
            break
