# -*- coding: utf-8 -*-
"""Step 0: 扫描 assets/*.ko 的 stack_canary 偏移（mrs x?, sp_el0 后紧跟 ldr x?, [x?, #imm]）。"""
import sys, os, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile

KOS = {
    "pps_core": "<data-dir>/assets/pps_core.ko",
    "oplus_chg_v2": "<data-dir>/assets/oplus_chg_v2.ko",
}
for tag, path in KOS.items():
    e = ELFFile(open(path, "rb"))
    sec = e.get_section_by_name(".text")
    d = sec.data()
    hist = collections.Counter()
    samples = []
    for i in range(0, len(d) - 16, 4):
        w = struct.unpack_from("<I", d, i)[0]
        if (w & 0xFFFFFFE0) != 0xD5384100:  # MRS Xt, SP_EL0
            continue
        rt = w & 0x1F
        for k in (1, 2):
            w2 = struct.unpack_from("<I", d, i + 4 * k)[0]
            # LDR (immediate, unsigned offset, 64-bit): 0xF9400000 mask 0xFFC00000
            if (w2 & 0xFFC00000) == 0xF9400000:
                rn = (w2 >> 5) & 0x1F
                imm = ((w2 >> 10) & 0xFFF) << 3
                if rn == rt:
                    hist[imm] += 1
                    if len(samples) < 5:
                        samples.append((i, rt, k, imm))
                    break
    print("== %s: mrs sp_el0 + ldr same reg, offset histogram ==" % tag)
    for imm, n in hist.most_common(8):
        print("   offset=%-6d (0x%x) count=%d" % (imm, imm, n))
    print("   samples:", samples[:5])
