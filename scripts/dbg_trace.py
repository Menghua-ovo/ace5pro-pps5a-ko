import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trace as T
tr = T.Tracer()
f = tr.func_by_name["oplus_pps_probe"][0]
secname = tr.fe.sections[f["shndx"]]["name"]
data = tr.fe.sec_by_name[secname]["data"]
rmap = tr.rmap[secname]
from elfutil import disasm
addr = 0xac0a8
while addr <= 0xac13c:
    w = struct.unpack_from("<I", data, addr)[0]
    mn, ops, tgt = disasm(w, addr)
    print("0x%06x %-8s %-30s rel=%s" % (addr, mn, ops, rmap.get(addr)))
    addr += 4
