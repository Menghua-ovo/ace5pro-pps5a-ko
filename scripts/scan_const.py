# -*- coding: utf-8 -*-
"""扫描 .text 中 MOVZ/MOVK 立即数（给定值），按函数过滤汇总。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf

KO = "<data-dir>/assets/oplus_chg_v2.ko"
fe = FastElf(KO)
sec = fe.sec_by_name[".text"]
data = sec["data"]
si = sec["i"]
vals = [int(x, 0) for x in sys.argv[1].split(",")]
filt = sys.argv[2] if len(sys.argv) > 2 else ""
for i in range(0, len(data) - 3, 4):
    w = struct.unpack_from("<I", data, i)[0]
    # MOVZ: sf 1/0, opc=10, 100101, hw, imm16, rd
    if (w & 0x7F800000) not in (0x52800000, 0xD2800000):
        continue
    imm16 = (w >> 5) & 0xFFFF
    hw = (w >> 21) & 3
    if hw != 0:
        continue
    if imm16 not in vals:
        continue
    f = fe.func_at(si, i)
    if not f:
        continue
    if filt and filt not in f["name"]:
        continue
    print("0x%06x movz #0x%x (%d) func=%s" % (i, imm16, imm16, f["name"]))
