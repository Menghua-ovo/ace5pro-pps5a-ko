# -*- coding: utf-8 -*-
"""Phase 3-A2: 7 项离线硬门禁校验（pps55w_ro_min.ko）。"""
import sys, os, re, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile

KO = "<data-dir>/poc_ro_min/pps55w_ro_min.ko"
CMD = "<data-dir>/poc_ro_min/.pps55w_ro_min.o.cmd"
SRC = "<data-dir>/poc_ro_min/pps55w_ro_min.c"
WHITE = {"__stack_chk_fail", "_printk", "alt_cb_patch_nops", "kstrtoint", "memcpy", "memset",
         "module_layout", "param_ops_bool", "param_ops_int", "register_kprobe", "unregister_kprobe"}
ASSETS_CRC = {"__stack_chk_fail": 0xf0fdf6cb, "_printk": 0x92997ed8, "alt_cb_patch_nops": 0xa65c6def,
              "kstrtoint": 0x8c8569cb, "memcpy": 0x4829a47e, "memset": 0xdcb764ad,
              "module_layout": 0x4e276f37, "param_ops_bool": 0x327f4ed5, "param_ops_int": 0xa8d76d3d,
              "register_kprobe": 0x0472cf3b, "unregister_kprobe": 0xeb78b1ed}

e = ELFFile(open(KO, "rb"))
ok = {}

# 1 this_module size
tm = e.get_section_by_name(".gnu.linkonce.this_module")
ok["1_this_module_0x600"] = (tm["sh_size"] == 0x600)

# 2/3 reloc offsets
rel = {}
rs = e.get_section_by_name(".rela.gnu.linkonce.this_module")
st = e.get_section(rs["sh_link"])
for r in rs.iter_relocations():
    rel[st.get_symbol(r["r_info_sym"]).name] = r["r_offset"]
ok["2_init_module_0x188"] = (rel.get("init_module") == 0x188)
ok["3_cleanup_module_0x5b8"] = (rel.get("cleanup_module") == 0x5b8)

# 4 kCFI hash before init_module
symtab = e.get_section_by_name(".symtab")
init = next(s for s in symtab.iter_symbols() if s.name == "init_module")
sec = e.get_section(init["st_shndx"])
off = init["st_value"] - sec["sh_addr"]
d = sec.data()
kcfi = struct.unpack_from("<I", d, off - 4)[0]
ok["4_kcfi_0x36b1c5a6"] = (kcfi == 0x36b1c5a6)

# 5 note.gnu.property
np = e.get_section_by_name(".note.gnu.property")
nd = np.data()
props = []
p = 0
while p + 12 <= len(nd):
    namesz, descsz, typ = struct.unpack_from("<III", nd, p); p += 12
    p += (namesz + 3) & ~3
    desc = nd[p:p + descsz]; p += (descsz + 3) & ~3
    if typ == 5:
        q = 0
        while q + 8 <= len(desc):
            pt, psz = struct.unpack_from("<II", desc, q); q += 8
            props.append((pt, desc[q:q + psz].hex())); q += (psz + 7) & ~7
feat = [v for t, v in props if t == 0xC0000000]
ok["5_note_property_0x02000000"] = (feat == ["02000000"])

# 6 stack-protector-guard-offset from .cmd
cmd = open(CMD, encoding="utf-8", errors="replace").read()
m = re.search(r"-mstack-protector-guard-offset=(\d+)", cmd)
guard = int(m.group(1)) if m else None
ok["6_guard_offset_1568"] = (guard == 1568)

# 7a undefined symbols within whitelist
und = sorted({s.name for s in symtab.iter_symbols() if s["st_shndx"] == "SHN_UNDEF" and s.name})
ok["7a_undef_within_whitelist"] = all(u in WHITE for u in und)

# 7b __versions non-zero and matching
v = e.get_section_by_name("__versions")
vd = v.data()
vers = {}
for i in range(0, len(vd) - 63, 64):
    crc = struct.unpack_from("<Q", vd, i)[0] & 0xffffffff
    nm = vd[i + 8:i + 64].split(b"\x00")[0].decode()
    vers[nm] = crc
ok["7b_versions_nonzero_and_match"] = (len(vers) > 0 and
                                       all(c != 0 and ASSETS_CRC.get(n) == c for n, c in vers.items()))

# 7c source audit: zero target writes
txt = open(SRC, encoding="utf-8").read()
checks = {
    "WRITE_ONCE": len(re.findall(r"WRITE_ONCE\s*\(", txt)),
    "copy_to_user": len(re.findall(r"copy_to_user\s*\(", txt)),
    "probe_kernel_write": len(re.findall(r"probe_kernel_write\s*\(", txt)),
    "target_ptr_assign": len(re.findall(r"\*\([^;=]*\)\s*=[^=]", txt)),
    "target_field_assign": len(re.findall(r"\b(chip|cpa|votable|puc|rows)\s*(->|\[[^\]]*\])\s*=[^=]", txt)),
    "memset": len(re.findall(r"memset\s*\(", txt)),
    "memcpy": len(re.findall(r"memcpy\s*\(", txt)),
}
ok["7c_source_zero_target_write"] = (checks["WRITE_ONCE"] == 0 and checks["copy_to_user"] == 0 and
                                     checks["probe_kernel_write"] == 0 and checks["target_ptr_assign"] == 0 and
                                     checks["target_field_assign"] == 0)

print("== 7 项硬门禁 ==")
for k, v in ok.items():
    print("%-32s %s" % (k, "PASS" if v else "FAIL"))
print("ALL_PASS:", all(ok.values()))
print("undef(%d): %s" % (len(und), ", ".join(und)))
print("versions(%d): %s" % (len(vers), " ".join("%s=0x%08x" % (k, c) for k, c in sorted(vers.items()))))
print("kcfi=0x%08x guard=%s note=%s" % (kcfi, guard, feat))
print("src_audit:", checks)
