# -*- coding: utf-8 -*-
"""Phase 3-B RCA: 三个 .ko 的 ELF ABI 硬字段比对（alt_instr 12 字节 / note type=5）。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile

KOS = {
    "probe": "<data-dir>/poc_ro/pps55w_ro_probe.ko",
    "pps_core": "<data-dir>/assets/pps_core.ko",
    "oplus_chg_v2": "<data-dir>/assets/oplus_chg_v2.ko",
}


def note_props(e):
    s = e.get_section_by_name(".note.gnu.property")
    if not s:
        return "no section"
    d = s.data()
    off = 0
    out = []
    while off + 12 <= len(d):
        namesz, descsz, typ = struct.unpack_from("<III", d, off)
        off += 12
        name = d[off:off + namesz].rstrip(b"\x00").decode()
        off += (namesz + 3) & ~3
        desc = d[off:off + descsz]
        off += (descsz + 3) & ~3
        if typ == 5:  # NT_GNU_PROPERTY_TYPE_0
            p = 0
            while p + 8 <= len(desc):
                pr_type, pr_datasz = struct.unpack_from("<II", desc, p)
                p += 8
                val = desc[p:p + pr_datasz]
                p += (pr_datasz + 7) & ~7
                out.append(("type=0x%x" % pr_type, val.hex()))
    return out


def sec_size(e, name):
    s = e.get_section_by_name(name)
    return s["sh_size"] if s else None


for tag, path in KOS.items():
    e = ELFFile(open(path, "rb"))
    print("=" * 74)
    print(tag, os.path.basename(path), os.path.getsize(path))
    print("  note.gnu.property:", note_props(e))
    print("  this_module size: 0x%x" % (sec_size(e, ".gnu.linkonce.this_module") or 0))
    rs = e.get_section_by_name(".rela.gnu.linkonce.this_module")
    if rs:
        st = e.get_section(rs["sh_link"])
        for r in rs.iter_relocations():
            sym = st.get_symbol(r["r_info_sym"])
            print("    reloc off=0x%x sym=%s type=%d addend=%d" % (r["r_offset"], sym.name, r["r_info_type"], r["r_addend"]))
    ai = e.get_section_by_name(".altinstructions")
    ra = e.get_section_by_name(".rela.altinstructions")
    if ai and ra:
        d = ai.data()
        st = e.get_section(ra["sh_link"])
        seen = set()
        for r in ra.iter_relocations():
            sym = st.get_symbol(r["r_info_sym"])
            if sym.name != "alt_cb_patch_nops":
                continue
            ent = (r["r_offset"] - 4) // 12 * 12
            if ent in seen:
                continue
            seen.add(ent)
            orig_off, alt_off, cap, orig_len, alt_len = struct.unpack_from("<iiHBB", d, ent)
            print("    alt_instr[%d] @0x%x cpucap=0x%x (%d) orig_len=%d alt_len=%d" % (
                ent // 12, ent, cap, cap, orig_len, alt_len))
    symtab = e.get_section_by_name(".symtab")
    init = None
    for s in symtab.iter_symbols():
        if s.name == "init_module":
            init = s
            break
    if init:
        sec = e.get_section(init["st_shndx"])
        off = init["st_value"] - sec["sh_addr"]
        code = sec.data()[off:off + 16]
        words = struct.unpack_from("<4I", code, 0)
        print("  init_module @0x%x first words: %s" % (init["st_value"], " ".join("0x%08x" % w for w in words)))
        print("  init_module[0]=0x%08x [1]=0x%08x  (bti c=0xd503245f, paciasp=0xd503233f)" % (words[0], words[1]))
