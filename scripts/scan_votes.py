import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
sec = fe.sec_by_name[".text"]; data = sec["data"]; si = sec["i"]
# 找 bl vote（CALL26 重定位 sym=vote），回看 8 条指令内是否有 ldr x0,[xN,#0xd0]
import bisect
addrs = []
for i in range(0, len(data) - 3, 4):
    w = struct.unpack_from("<I", data, i)[0]
    if (w & 0xFC000000) == 0x94000000:
        addrs.append(i)
votes = []
for rsec, arr in fe.relas.items():
    if rsec != ".rela.text": continue
    for (r_off, typ, sym, addend) in arr:
        if fe.syms[sym]["name"] == "vote" and typ == 283:
            votes.append(r_off)
print("vote call sites", len(votes))
for v in sorted(votes):
    hit = None
    for k in range(1, 9):
        off = v - 4 * k
        if off < 0: break
        w = struct.unpack_from("<I", data, off)[0]
        # ldr x0, [xN, #0xd0] : 0xF9400000 | (imm12<<10) | rn<<5 | rt(0)
        if (w & 0xFFC00000) == 0xF9400000 and ((w >> 10) & 0xFFF) == 0x1a and (w & 0x1F) == 0:
            hit = off
            break
    if hit is not None:
        f = fe.func_at(si, v)
        print("0x%06x func=%s (ldr x0,[xN,#0xd0] at 0x%06x)" % (v, f["name"] if f else None, hit))
