import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf, find_strings, log
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
for needle in ["oplus,curr_max_ma", "curr_max_ma", "pps_over_high_or_low_current", "oplus,target_vbus_mv", "target_vbus_mv", "oplus,pps_charge"]:
    for s in fe.sections:
        if s["type"] != 1:
            continue
        hits = find_strings(s["data"], needle)
        if hits:
            print(needle, "->", s["name"], hits[:5])
# 看这些字符串节里重定位索引是否有内容
sec = fe.sec_by_name[".rodata.str1.1"]
idx = fe.target_index.get(sec["i"], {})
print("rodata.str1.1 target index entries", len(idx), "min/max key", min(idx) if idx else None, max(idx) if idx else None)
off = find_strings(sec["data"], "oplus,curr_max_ma")
print("curr_max_ma offsets", off)
for o in off[:3]:
    for k in range(-8, 9):
        if o + k in idx:
            print("  hit at", o + k, idx[o + k])
