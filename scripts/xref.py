# -*- coding: utf-8 -*-
"""字符串 → 重定位 → 函数 的交叉引用定位。"""
import sys, os, re, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elfutil import Ko, find_string

KO = "<data-dir>/assets/oplus_chg_v2.ko"


def xref(ko, needle, sections=(".rodata.str1.1", ".rodata", ".rodata.str", ".init.rodata"),
         relsecs=(".rela.text", ".rela.init.text")):
    out = []
    for sname in sections:
        sec = ko.sections.get(sname)
        if sec is None:
            continue
        data = sec.data()
        for off in find_string(data, needle):
            for rsec in relsecs:
                for r in ko.relocs(rsec):
                    tsec, toff = ko.target(r)
                    if tsec is None:
                        continue
                    if ko.secname_of(tsec) != sname:
                        continue
                    if off <= toff < off + len(needle) + 1:
                        f = ko.func_at(rsec.replace(".rela.", ""), r["off"])
                        out.append({"str": needle, "section": sname, "stroff": off,
                                    "insn": r["off"], "reloc": r["type"], "addend": r["addend"],
                                    "func": f["name"] if f else None,
                                    "func_addr": f["value"] if f else None})
    return out


if __name__ == "__main__":
    ko = Ko(KO)
    needles = sys.argv[1:]
    res = {}
    for n in needles:
        xs = xref(ko, n)
        # 去重（同一指令多条重定位）
        seen = set()
        uniq = []
        for x in xs:
            k = (x["insn"], x["reloc"])
            if k in seen:
                continue
            seen.add(k)
            uniq.append(x)
        res[n] = uniq
        print("== %s : %d xrefs" % (n, len(uniq)))
        for x in uniq:
            print("   %-50s insn=0x%06x reloc=%d addend=0x%x func=%s" % (
                x["section"], x["insn"], x["reloc"], x["addend"], x["func"]))
    json.dump(res, open("<data-dir>/xref_%s.json" %
                        re.sub(r"[^A-Za-z0-9]+", "_", "_".join(needles))[:60], "w"),
              ensure_ascii=False, indent=1)
