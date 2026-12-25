# -*- coding: utf-8 -*-
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf

WANT = ["__stack_chk_fail", "_printk", "alt_cb_patch_nops", "kstrtoint", "memcpy", "memset",
        "module_layout", "param_ops_bool", "param_ops_int", "register_kprobe", "unregister_kprobe"]
for path in sys.argv[1:]:
    fe = FastElf(path)
    print("=" * 70)
    print(path, os.path.getsize(path))
    mi = fe.sec_by_name.get(".modinfo")
    if mi:
        for s in mi["data"].split(b"\x00"):
            if s.startswith(b"vermagic="):
                print("  ", s.decode("utf-8", "replace"))
    tm = fe.sec_by_name.get(".gnu.linkonce.this_module")
    print("   this_module size = 0x%x" % (tm["size"] if tm else 0))
    v = fe.sec_by_name.get("__versions")
    d = v["data"]
    found = {}
    for i in range(0, len(d) - 63, 64):
        crc = struct.unpack_from("<Q", d, i)[0]
        name = d[i+8:i+64].split(b"\x00")[0].decode("utf-8", "replace")
        found[name] = crc
    for w in WANT:
        if w in found:
            print("   %-22s crc=0x%08x" % (w, found[w]))
    print("   total versions", len(d) // 64)
    # undefined symbols
    und = sorted({s["name"] for s in fe.syms if s["shndx"] == 0 and s["name"]})
    print("   undefined syms:", len(und))
    for u in und:
        print("      ", u)
