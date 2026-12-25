# -*- coding: utf-8 -*-
"""定位 oplus_pps_monitor_work 符号被写入的 chip 偏移（全 .rela.* 搜索）。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf

KO = "<data-dir>/assets/oplus_chg_v2.ko"
fe = FastElf(KO)
target = "oplus_pps_monitor_work"
for rname, arr in fe.relas.items():
    for (r_off, typ, sym, addend) in arr:
        nm = fe.syms[sym]["name"]
        if nm == target:
            print("reloc @0x%06x sec=%s type=%d" % (r_off, rname, typ))
print("done")
