import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
rs = e.get_section_by_name(".rela.text")
n = 0
for r in rs.iter_relocations():
    if r["r_offset"] in (0x58, 0x64, 0x70, 0x78, 0x178, 0x18c):
        sym = e.get_section(rs["sh_link"]).get_symbol(r["r_info_sym"])
        print(hex(r["r_offset"]), "type", r["r_info_type"], "symidx", r["r_info_sym"],
              "sym", repr(sym.name), "shndx", sym["st_shndx"], "val", hex(sym["st_value"]),
              "addend", hex(r["r_addend"]))
        n += 1
print("found", n)
