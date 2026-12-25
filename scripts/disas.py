# -*- coding: utf-8 -*-
"""函数级反汇编（ARM64 轻量解码 + 重定位/符号注解）。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
from elfutil import disasm

KO = "<data-dir>/assets/oplus_chg_v2.ko"


class Dis:
    def __init__(self):
        self.fe = FastElf(KO)
        self.rmap = {}
        for rname, arr in self.fe.relas.items():
            rsec = rname.replace(".rela", "", 1)
            m = self.rmap.setdefault(rsec, {})
            for (r_off, typ, sym, addend) in arr:
                sy = self.fe.syms[sym]
                tgt_sec = None
                if 0 < sy["shndx"] < len(self.fe.sections):
                    tgt_sec = self.fe.sections[sy["shndx"]]["name"]
                m[r_off] = (typ, sy["name"], tgt_sec, sy["value"] + addend)
        self.func_by_name = {}
        for f in self.fe.funcs:
            self.func_by_name.setdefault(f["name"], []).append(f)
        # 地址 -> 符号名（用于 BL 注解）
        self.addr_name = {}
        for f in self.fe.funcs:
            self.addr_name.setdefault((f["shndx"], f["value"]), f["name"])
        for s in self.fe.syms:
            if s["type"] == 0 and s["shndx"] < len(self.fe.sections):
                self.addr_name.setdefault((s["shndx"], s["value"]), s["name"])

    def sec_of(self, name):
        return self.fe.sec_by_name[name]

    def cstr(self, secname, off):
        s = self.fe.sec_by_name.get(secname)
        if not s:
            return None
        d = s["data"]
        if off >= len(d):
            return None
        e = d.find(b"\x00", off)
        return d[off:e].decode("utf-8", "replace")

    def func(self, name, max_insns=4000, start_off=None, end_off=None):
        cands = self.func_by_name.get(name)
        if not cands:
            raise SystemExit("func not found: " + name)
        f = cands[0]
        secname = self.fe.sections[f["shndx"]]["name"]
        data = self.fe.sec_by_name[secname]["data"]
        base = f["value"]
        start = base if start_off is None else base + start_off
        end = base + f["size"] if end_off is None else base + end_off
        rmap = self.rmap.get(secname, {})
        out = []
        addr = start
        n = 0
        while addr < end and n < max_insns:
            w = struct.unpack_from("<I", data, addr)[0]
            mn, ops, tgt = disasm(w, addr)
            note = ""
            if addr in rmap:
                typ, symname, tsec, toff = rmap[addr]
                if tsec and tsec.startswith(".rodata"):
                    s = self.cstr(tsec, toff)
                    note = ' ; %s+0x%x "%s"' % (tsec, toff, s if s else "?")
                elif symname:
                    note = " ; sym=%s" % symname
                else:
                    note = " ; %s+0x%x (type %d)" % (tsec or "?", toff, typ)
            elif mn in ("bl", "b") and tgt is not None:
                nm = self.addr_name.get((f["shndx"], tgt))
                if nm:
                    note = " ; -> %s" % nm
            out.append("0x%06x: %08x  %-8s %-42s%s" % (addr, w, mn, ops, note))
            addr += 4
            n += 1
        return "\n".join(out)


if __name__ == "__main__":
    d = Dis()
    args = sys.argv[1:]
    name = args[0]
    s = int(args[1], 16) if len(args) > 1 else None
    e = int(args[2], 16) if len(args) > 2 else None
    print(d.func(name, start_off=s, end_off=e))
