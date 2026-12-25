# -*- coding: utf-8 -*-
"""Phase 4-A: 7 项硬门禁 + 写入点源码审计（pps55w_rw_poc.ko）。"""
import sys, os, re, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile

KO = "<data-dir>/poc_rw/pps55w_rw_poc.ko"
CMD = "<data-dir>/poc_rw/.pps55w_rw_poc.o.cmd"
SRC = "<data-dir>/poc_rw/pps55w_rw_poc.c"
WHITE = {"__stack_chk_fail", "_printk", "alt_cb_patch_nops", "kstrtoint", "memcpy", "memset",
         "module_layout", "param_ops_bool", "param_ops_int", "register_kprobe", "unregister_kprobe"}
ASSETS_CRC = {"__stack_chk_fail": 0xf0fdf6cb, "_printk": 0x92997ed8, "alt_cb_patch_nops": 0xa65c6def,
              "kstrtoint": 0x8c8569cb, "memcpy": 0x4829a47e, "memset": 0xdcb764ad,
              "module_layout": 0x4e276f37, "param_ops_bool": 0x327f4ed5, "param_ops_int": 0xa8d76d3d,
              "register_kprobe": 0x0472cf3b, "unregister_kprobe": 0xeb78b1ed}

e = ELFFile(open(KO, "rb"))
ok = {}
tm = e.get_section_by_name(".gnu.linkonce.this_module")
ok["1_this_module_0x600"] = (tm["sh_size"] == 0x600)
rel = {}
rs = e.get_section_by_name(".rela.gnu.linkonce.this_module")
st = e.get_section(rs["sh_link"])
for r in rs.iter_relocations():
    rel[st.get_symbol(r["r_info_sym"]).name] = r["r_offset"]
ok["2_init_module_0x188"] = (rel.get("init_module") == 0x188)
ok["3_cleanup_module_0x5b8"] = (rel.get("cleanup_module") == 0x5b8)

symtab = e.get_section_by_name(".symtab")
init = next(s for s in symtab.iter_symbols() if s.name == "init_module")
sec = e.get_section(init["st_shndx"])
off = init["st_value"] - sec["sh_addr"]
d = sec.data()
kcfi = struct.unpack_from("<I", d, off - 4)[0]
ok["4_kcfi_0x36b1c5a6"] = (kcfi == 0x36b1c5a6)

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

cmd = open(CMD, encoding="utf-8", errors="replace").read()
m = re.search(r"-mstack-protector-guard-offset=(\d+)", cmd)
guard = int(m.group(1)) if m else None
ok["6_guard_offset_1568"] = (guard == 1568)

und = sorted({s.name for s in symtab.iter_symbols() if s["st_shndx"] == "SHN_UNDEF" and s.name})
ok["7a_undef_within_whitelist"] = all(u in WHITE for u in und)
v = e.get_section_by_name("__versions")
vd = v.data()
vers = {}
for i in range(0, len(vd) - 63, 64):
    crc = struct.unpack_from("<Q", vd, i)[0] & 0xffffffff
    nm = vd[i + 8:i + 64].split(b"\x00")[0].decode()
    vers[nm] = crc
ok["7b_versions_nonzero_and_match"] = (len(vers) > 0 and
                                       all(c != 0 and ASSETS_CRC.get(n) == c for n, c in vers.items()))

# ---- 源码写入点审计 ----
txt = open(SRC, encoding="utf-8").read()
lines = txt.splitlines()
# 找每个 WRITE_ONCE 所在函数
func_of = {}
cur = None
for i, l in enumerate(lines, 1):
    mf = re.match(r"static\s+\w[\w\s\*]*?\b(\w+)\s*\(", l)
    if mf:
        cur = mf.group(1)
    if "WRITE_ONCE(" in l:
        func_of.setdefault(cur, []).append(i)
write_funcs = sorted(func_of.keys())
ok["7c_writes_only_in_patch_and_rollback"] = (set(write_funcs) <= {"patch_u32", "rollback_all"}
                                              and len(write_funcs) == 2)
# dry_run 在 patch_u32 中先于 WRITE_ONCE 返回
pu = txt.split("static int patch_u32")[1].split("\n}\n")[0]
dry_pos = pu.find("if (dry_run)")
wr_pos = pu.find("WRITE_ONCE(")
ok["7d_dry_run_before_write"] = (0 <= dry_pos < wr_pos)
# force_bad_fp 在 take_snap 中使 cfg 偏移并返回 -1（→ 不进入 patch_pps）
ts = txt.split("static int take_snap")[1].split("\n}\n")[0]
ok["7e_force_bad_fp_path"] = ("if (force_bad_fp)" in ts and "return -1;" in ts)
# 备份上限 256
ok["7f_bak_256"] = ("#define BAK_MAX\t\t\t256" in txt or "BAK_MAX" in txt and "256" in txt)
checks = {
    "WRITE_ONCE": len(re.findall(r"WRITE_ONCE\s*\(", txt)),
    "memset": len(re.findall(r"memset\s*\(", txt)),
    "memcpy": len(re.findall(r"memcpy\s*\(", txt)),
    "mutex": len(re.findall(r"mutex_lock|mutex_unlock", txt)),
    "kmalloc": len(re.findall(r"kmalloc|kfree\(", txt)),
}

print("== 7 项硬门禁 ==")
for k, v2 in ok.items():
    print("%-40s %s" % (k, "PASS" if v2 else "FAIL"))
print("ALL_PASS:", all(ok.values()))
print("undef(%d): %s" % (len(und), ", ".join(und)))
print("versions(%d): %s" % (len(vers), " ".join("%s=0x%08x" % (k, c) for k, c in sorted(vers.items()))))
print("kcfi=0x%08x guard=%s note=%s" % (kcfi, guard, feat))
print("WRITE_ONCE funcs:", func_of)
print("src_counts:", checks)
