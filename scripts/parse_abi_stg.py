# -*- coding: utf-8 -*-
"""从 android/abi_gki_aarch64.stg 提取 11 符号 CRC，并与 assets 的 9 个 CRC 交叉验真。"""
import re
import sys

STG = "<kernel-tree>/android/abi_gki_aarch64.stg"
WANT = ["__stack_chk_fail", "_printk", "alt_cb_patch_nops", "kstrtoint", "memcpy", "memset",
        "module_layout", "param_ops_bool", "param_ops_int", "register_kprobe", "unregister_kprobe"]
ASSETS = {
    "__stack_chk_fail": 0xf0fdf6cb, "_printk": 0x92997ed8, "alt_cb_patch_nops": 0xa65c6def,
    "kstrtoint": 0x8c8569cb, "memcpy": 0x4829a47e, "memset": 0xdcb764ad,
    "module_layout": 0x4e276f37, "param_ops_bool": 0x327f4ed5, "param_ops_int": 0xa8d76d3d,
}
txt = open(STG, encoding="utf-8", errors="replace").read()
blocks = re.findall(r"elf_symbol\s*\{(.*?)\n\}", txt, re.S)
print("elf_symbol blocks:", len(blocks))
found = {}
for b in blocks:
    m = re.search(r'name:\s*"([^"]+)"', b)
    if not m or m.group(1) not in WANT:
        continue
    nm = m.group(1)
    crc = re.search(r"crc:\s*0x([0-9a-fA-F]+)", b)
    isdef = re.search(r"is_defined:\s*(true|false)", b)
    typ = re.search(r"type:\s*(\w+)", b)
    bind = re.search(r"binding:\s*(\w+)", b)
    found[nm] = {"crc": int(crc.group(1), 16) if crc else None,
                 "defined": isdef.group(1) if isdef else "?",
                 "type": typ.group(1) if typ else "?", "binding": bind.group(1) if bind else "?"}
print("matched:", len(found))
for w in WANT:
    f = found.get(w)
    if not f:
        print("%-22s NOT FOUND" % w)
        continue
    a = ASSETS.get(w)
    ok = "n/a" if a is None else ("MATCH" if a == f["crc"] else "MISMATCH(assets=0x%08x)" % a)
    print("%-22s crc=0x%08x defined=%-5s %-9s %-7s %s" % (w, f["crc"], f["defined"], f["type"], f["binding"], ok))
