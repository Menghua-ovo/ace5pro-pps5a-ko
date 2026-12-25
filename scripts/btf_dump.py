# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
b = Btf(e.get_section_by_name(".BTF").data(), base_type_id=141765, base_str_off=2495350)
want = sys.argv[1:] or ["pps_ic", "oplus_pps_config", "pps_target_curr_max_ma", "pps_max_time_ms", "pps_full_curve", "default_pps_normal_high_temp"]
for name in want:
    for t in b.find(4, name) + b.find(5, name):
        if t["name"] == name:
            print(b.dump_struct(t, maxmem=300))
            print()
