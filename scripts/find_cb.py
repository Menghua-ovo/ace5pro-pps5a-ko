import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
for addr in [0xb70c0]:
    f = fe.func_at(fe.sec_by_name[".text"]["i"], addr)
    print("addr 0x%x -> %s" % (addr, f["name"] if f else None))
# find functions whose name contains pps_curr / curr_votable
for f in fe.funcs:
    if "pps" in f["name"] and any(k in f["name"] for k in ["curr", "vot", "vote"]):
        print("  %-60s 0x%x size=%d" % (f["name"], f["value"], f["size"]))
