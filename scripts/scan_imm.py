# -*- coding: utf-8 -*-
"""扫描 .text 中 add/sub xD, xN, #imm（立即数）与 adrp+add 形式的地址构造，按函数汇总。"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf

KO = "<data-dir>/assets/oplus_chg_v2.ko"
fe = FastElf(KO)
sec = fe.sec_by_name[".text"]
data = sec["data"]
si = sec["i"]

imm = int(sys.argv[1], 16)
filt = sys.argv[2] if len(sys.argv) > 2 else ""
seen = {}
for i in range(0, len(data) - 3, 4):
    w = struct.unpack_from("<I", data, i)[0]
    # ADD (immediate) 64-bit: 0x91000000 mask 0xFF800000 ; 32-bit 0x11000000
    if (w & 0x1F800000) not in (0x11000000, 0x91000000):
        continue
    imm12 = (w >> 10) & 0xFFF
    sh = (w >> 22) & 1
    if imm12 << (12 if sh else 0) != imm:
        continue
    rd = w & 0x1F
    rn = (w >> 5) & 0x1F
    f = fe.func_at(si, i)
    if not f:
        continue
    if filt and filt not in f["name"]:
        continue
    print("0x%06x add x%d, x%d, #0x%x  func=%s" % (i, rd, rn, imm, f["name"]))
