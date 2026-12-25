import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
t = fe.sec_by_name[".text"]
print("text idx", t["i"], "size", t["size"])
print("funcs in sec", len(fe.func_by_sec.get(t["i"], [])))
print("func_at", fe.func_at(t["i"], 0x66440))
import bisect
vals = fe.func_vals[t["i"]]
i = bisect.bisect_right(vals, 0x66440) - 1
print("idx", i, "val", hex(vals[i]) if i >= 0 else None)
for f in fe.func_by_sec[t["i"]][max(0, i-2):i+3]:
    print("  ", hex(f["value"]), f["size"], f["name"])
