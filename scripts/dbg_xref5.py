import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xref_fast as X
fe = X.FastElf(X.KO)
s = fe.sec_by_name[".rodata.str1.1"]
off = X.find_strings(s["data"], "oplus,curr_max_ma")[0]
idx = fe.target_index.get(s["i"], {})
print("idx keys", len(idx), "hit at off", idx.get(off))
for k in range(0, 20):
    if off + k in idx:
        print("k", k, idx[off + k])
hits = []
for k in range(0, 20):
    for (rsec, r_off, typ, symname) in idx.get(off + k, []):
        sec = fe.sec_by_name.get(rsec)
        fn = fe.func_at(sec["i"], r_off) if sec else None
        print("rsec", repr(rsec), "r_off", hex(r_off), "sec", sec["i"] if sec else None, "fn", fn["name"] if fn else None)
