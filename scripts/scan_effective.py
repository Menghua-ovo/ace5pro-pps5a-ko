import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
sec = fe.sec_by_name[".text"]; data = sec["data"]; si = sec["i"]
targets = set(sys.argv[1:])
for rsec, arr in fe.relas.items():
    if rsec != ".rela.text": continue
    for (r_off, typ, sym, addend) in arr:
        if typ != 283: continue
        name = fe.syms[sym]["name"]
        if name not in targets: continue
        f = fe.func_at(si, r_off)
        # 回看 8 条指令找 ldr x0,[xN,#0xd0]
        hit = None
        for k in range(1, 9):
            off = r_off - 4 * k
            if off < 0: break
            w = struct.unpack_from("<I", data, off)[0]
            if (w & 0xFFC00000) == 0xF9400000 and ((w >> 10) & 0xFFF) == 0x1a and (w & 0x1F) == 0:
                hit = off
        if hit is not None:
            print("0x%06x %-28s func=%s" % (r_off, name, f["name"] if f else None))
