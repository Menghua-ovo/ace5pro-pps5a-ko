import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
pats = sys.argv[1:]
for f in fe.funcs:
    n = f["name"]
    if any(p in n for p in pats):
        print("%-70s 0x%x size=%d" % (n, f["value"], f["size"]))
