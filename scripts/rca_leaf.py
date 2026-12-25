# -*- coding: utf-8 -*-
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
for tag, path in [("pps_core", "<data-dir>/assets/pps_core.ko"),
                  ("probe", "<data-dir>/poc_ro/pps55w_ro_probe.ko")]:
    e = ELFFile(open(path, "rb"))
    st = e.get_section_by_name(".symtab")
    n = 0
    print("==", tag)
    for s in st.iter_symbols():
        if s["st_info"]["type"] != "STT_FUNC" or s["st_size"] == 0 or s["st_shndx"] in ("SHN_UNDEF", "SHN_ABS"):
            continue
        sec = e.get_section(s["st_shndx"])
        if not (sec["sh_flags"] & 4):
            continue
        off = s["st_value"] - sec["sh_addr"]
        w = struct.unpack_from("<I", sec.data(), off)[0]
        print("  %-28s @0x%x first=0x%08x %s" % (s.name, s["st_value"], w,
              "paciasp" if w == 0xd503233f else ("bti c" if w == 0xd503245f else "")))
        n += 1
        if n >= 5:
            break
