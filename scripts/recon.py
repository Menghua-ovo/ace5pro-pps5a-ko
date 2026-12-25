import sys, os, re, json, collections
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from elftools.elf.sections import SymbolTableSection

KO = "<data-dir>/assets/oplus_chg_v2.ko"

f = open(KO, "rb")
e = ELFFile(f)
print("== symbols ==")
tot = 0
for s in e.iter_sections():
    if isinstance(s, SymbolTableSection):
        n = len(list(s.iter_symbols()))
        print(s.name, n)
        tot += n
print("total syms", tot)
symtab = e.get_section_by_name(".symtab")
names = []
for sym in symtab.iter_symbols():
    n = sym.name
    if re.search(r"pps|ufcs|cpa|votable|of_property|of_get_child|adsp|virtual_pps", n, re.I):
        names.append((n, sym["st_info"]["type"], sym["st_value"], sym["st_size"], sym["st_shndx"]))
print("key symbols", len(names))
for n in names:
    print("  %-80s %-8s 0x%x size=%d shndx=%s" % n)
print("== reloc sections ==")
for s in e.iter_sections():
    if isinstance(s, RelocationSection):
        print(s.name, s["sh_size"] // s["sh_entsize"], "entries")
print("== BTF header ==")
btf = e.get_section_by_name(".BTF")
if btf:
    d = btf.data()
    import struct
    magic, ver, flags, hdr_len = struct.unpack_from("<HBBI", d, 0)
    type_off, type_len, str_off, str_len = struct.unpack_from("<IIII", d, 8)
    print("magic=0x%x version=%d flags=%d hdr_len=%d type_off=%d type_len=%d str_off=%d str_len=%d" % (
        magic, ver, flags, hdr_len, type_off, type_len, str_off, str_len))
