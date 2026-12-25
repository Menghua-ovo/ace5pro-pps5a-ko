# -*- coding: utf-8 -*-
"""轻量抽象解释：跟踪 chip 基址 + 常量 + DT 属性字符串，输出 of_property 调用与 chip 字段写入。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
from elfutil import disasm

KO = "<data-dir>/assets/oplus_chg_v2.ko"


class Tracer:
    def __init__(self):
        self.fe = FastElf(KO)
        self.rmap = {}
        for rname, arr in self.fe.relas.items():
            rsec = rname.replace(".rela", "", 1)
            m = self.rmap.setdefault(rsec, {})
            for (r_off, typ, sym, addend) in arr:
                sy = self.fe.syms[sym]
                tsec = self.fe.sections[sy["shndx"]]["name"] if 0 < sy["shndx"] < len(self.fe.sections) else None
                m[r_off] = (typ, sy["name"], tsec, sy["value"] + addend)
        self.func_by_name = {}
        for f in self.fe.funcs:
            self.func_by_name.setdefault(f["name"], []).append(f)

    def cstr(self, secname, off):
        s = self.fe.sec_by_name.get(secname)
        if not s:
            return None
        d = s["data"]
        if off >= len(d):
            return None
        e = d.find(b"\x00", off)
        return d[off:e].decode("utf-8", "replace")

    def run(self, fname, verbose=False, chip_reg="x19", chip_at=None):
        f = self.func_by_name[fname][0]
        secname = self.fe.sections[f["shndx"]]["name"]
        data = self.fe.sec_by_name[secname]["data"]
        base, end = f["value"], f["value"] + f["size"]
        rmap = self.rmap.get(secname, {})
        regs = {chip_reg: ("chip", 0)}
        events = []
        addr = base
        last_const = {}
        while addr < end:
            w = struct.unpack_from("<I", data, addr)[0]
            mn, ops, tgt = disasm(w, addr)
            rel = rmap.get(addr)
            if mn == "adrp":
                rd = ops.split(",")[0].strip()
                regs[rd] = ("page", int(ops.split(",")[1].strip(), 16))
            elif mn == "add":
                parts = [p.strip() for p in ops.split(",")]
                if len(parts) == 3 and parts[2].startswith("#0x"):
                    rd, rn, imm = parts[0], parts[1], int(parts[2][3:], 16)
                    if rel and rel[2] and rel[2].startswith(".rodata"):
                        regs[rd] = ("str", rel[2], rel[3], self.cstr(rel[2], rel[3]))
                    else:
                        v = regs.get(rn)
                        if v is None:
                            regs[rd] = ("unk",)
                        elif v[0] == "chip":
                            regs[rd] = ("chip", v[1] + imm)
                        elif v[0] == "sp":
                            regs[rd] = ("sp", v[1] + imm)
                        elif v[0] == "page":
                            regs[rd] = ("addr", v[1] + imm)
                        elif v[0] == "const":
                            regs[rd] = ("const", v[1] + imm)
                        elif v[0] == "ptr":
                            regs[rd] = ("ptr", v[1] + imm)
                        else:
                            regs[rd] = ("unk",)
                else:
                    rd = parts[0]
                    regs[rd] = ("unk",)
            elif mn == "mov":
                parts = [p.strip() for p in ops.split(",")]
                regs[parts[0]] = regs.get(parts[1], ("unk",))
            elif mn in ("movz", "movk", "movn"):
                parts = [p.strip() for p in ops.split(",")]
                rd = parts[0]
                val = int(parts[1][1:], 16)
                if mn == "movn":
                    val = (~val) & 0xFFFFFFFFFFFFFFFF
                sh = 0
                if len(parts) > 2 and "lsl" in parts[2]:
                    sh = int(parts[2].split("#")[1])
                if mn == "movk":
                    old = regs.get(rd, ("const", 0))[1] if regs.get(rd, ("const", 0))[0] == "const" else 0
                    val = (old & ~(0xFFFF << sh)) | (val << sh)
                regs[rd] = ("const", val)
            elif mn == "ldr":
                m = ops.split("[")
                rd = m[0].split(",")[0].strip()
                inner = m[1].rstrip("]").split(",")
                rn = inner[0].strip()
                imm = int(inner[1].strip().lstrip("#"), 16) if len(inner) > 1 else 0
                base_v = regs.get(rn)
                if rel and rel[1]:
                    regs[rd] = ("sym", rel[1])
                elif base_v and base_v[0] == "chip":
                    regs[rd] = ("field", "chip", base_v[1] + imm)
                elif base_v and base_v[0] == "sym":
                    regs[rd] = ("field", base_v[1], imm)
                else:
                    regs[rd] = ("ptr", imm)
            elif mn == "ldp":
                parts = [p.strip() for p in ops.replace("]", "").split(",")]
                for r in parts[:2]:
                    regs[r] = ("unk",)
            elif mn in ("str",):
                m = ops.split("[")
                rs = m[0].split(",")[0].strip()
                inner = m[1].rstrip("]").split(",")
                rn = inner[0].strip()
                imm = int(inner[1].strip().lstrip("#"), 16) if len(inner) > 1 else 0
                base_v = regs.get(rn)
                val = regs.get(rs)
                if base_v and base_v[0] == "chip":
                    events.append(("store", addr, "chip+0x%x" % (base_v[1] + imm), val))
                elif base_v and base_v[0] == "str":
                    events.append(("store_str", addr, "?"))
            elif mn == "bl":
                sym = rel[1] if rel else ("addr:0x%x" % (tgt or 0))
                args = [regs.get("x%d" % i, ("unk",)) for i in range(5)]
                events.append(("call", addr, sym, args))
                for i in range(19):
                    regs.pop("x%d" % i, None)
                    regs.pop("w%d" % i, None)
            if chip_at is not None and addr == chip_at:
                regs[chip_reg] = ("chip", 0)
            addr += 4
        return f, events


def fmt(v):
    if v is None:
        return "?"
    if v[0] == "const":
        return "#0x%x" % v[1]
    if v[0] == "chip":
        return "chip+0x%x" % v[1]
    if v[0] == "str":
        return '"%s"' % (v[3] if len(v) > 3 else v[2])
    if v[0] == "sym":
        return "&" + v[1]
    if v[0] == "sp":
        return "sp+0x%x" % v[1]
    if v[0] == "field":
        return "%s+0x%x" % (v[1], v[2])
    return str(v)


if __name__ == "__main__":
    t = Tracer()
    fname = sys.argv[1]
    mode = sys.argv[2] if len(sys.argv) > 2 else "all"
    chip_reg = sys.argv[3] if len(sys.argv) > 3 else "x19"
    chip_at = int(sys.argv[4], 16) if len(sys.argv) > 4 else None
    f, events = t.run(fname, chip_reg=chip_reg, chip_at=chip_at)
    print("== %s @0x%x size=%d" % (fname, f["value"], f["size"]))
    for e in events:
        if e[0] == "call":
            sym, args = e[2], e[3]
            if mode == "all" or "of_" in sym or "vote" in sym or "create_votable" in sym or "ic_" in sym or "reg" in sym:
                print("0x%06x CALL %-44s x0=%-22s x1=%-40s x2=%-22s x3=%s x4=%s" % (
                    e[1], sym, fmt(args[0]), fmt(args[1]), fmt(args[2]), fmt(args[3]), fmt(args[4])))
        elif e[0] == "store":
            print("0x%06x STORE %-14s <- %s" % (e[1], e[2], fmt(e[3])))
