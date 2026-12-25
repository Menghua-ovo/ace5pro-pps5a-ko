import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
pat = re.compile(sys.argv[1] if len(sys.argv) > 1 else r"pps|cpa|ufcs", re.I)
for s in fe.syms:
    if s["type"] in (0, 1) and s["shndx"] < len(fe.sections) and s["size"] > 0:
        if pat.search(s["name"]) and not s["name"].startswith("__"):
            sec = fe.sections[s["shndx"]]["name"]
            if sec in (".bss", ".data", ".rodata"):
                print("%-60s %-8s %-8s 0x%x size=%d" % (s["name"], sec, ["NOTYPE", "OBJECT"][s["type"]], s["value"], s["size"]))
