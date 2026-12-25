# -*- coding: utf-8 -*-
"""扫描 .text 中访问指定结构体偏移的 LDR/STR（无符号立即数），按函数汇总。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf

KO = "<data-dir>/assets/oplus_chg_v2.ko"
fe = FastElf(KO)
sec = fe.sec_by_name[".text"]
data = sec["data"]
si = sec["i"]


def scan(off, size=2):
    """size: 2=word(32bit), 3=dword(64bit)"""
    hits = []
    for i in range(0, len(data) - 3, 4):
        w = struct.unpack_from("<I", data, i)[0]
        # LDR/STR unsigned immediate: bits 29:27=111, bit26=0, bits25:24=01
        if (w & 0x3B000000) != 0x39000000:
            continue
        sz = (w >> 30) & 3
        opc = (w >> 22) & 3
        imm12 = (w >> 10) & 0xFFF
        if sz != size:
            continue
        if imm12 << sz != off:
            continue
        rn = (w >> 5) & 0x1F
        rt = w & 0x1F
        kind = {0: "str", 1: "ldr", 2: "ldr?", 3: "ldrs"}[opc]
        f = fe.func_at(si, i)
        hits.append((i, kind, "x%d" % rn, "w%d" % rt, f["name"] if f else None))
    return hits


if __name__ == "__main__":
    off = int(sys.argv[1], 16)
    size = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    for (i, kind, rn, rt, fn) in scan(off, size):
        print("0x%06x %-4s [%s,#0x%x] rt=%s func=%s" % (i, kind, rn, off, rt, fn))
