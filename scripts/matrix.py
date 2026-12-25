# -*- coding: utf-8 -*-
"""把 trace 输出里的 of_property 调用 + BTF 结构体成员 合并成属性矩阵。"""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
from btf import Btf

RAW = "<data-dir>"
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
b = Btf(e.get_section_by_name(".BTF").data(), base_type_id=141765, base_str_off=2495350)


def load_struct(name):
    for t in b.find(4, name) + b.find(5, name):
        if t["name"] == name:
            return t
    return None


def member_at(t, byteoff):
    best = None
    for m in t["members"]:
        if m["bitoff"] // 8 == byteoff:
            best = m
    return best


def field_of(chip_struct, off, sub):
    """sub: [(base_off, struct_name)] 例如 [(0x888,'oplus_pps_config'),(0x938,'oplus_pps_limits')]"""
    for base, sname in sub:
        if base <= off < base + 0x200:
            st = load_struct(sname)
            if st and off - base < st["size"]:
                m = member_at(st, off - base)
                if m:
                    return "%s+0x%x (%s.%s)" % (sname.replace("oplus_", ""), off - base,
                                                sname, m["name"])
    st = load_struct(chip_struct)
    m = member_at(st, off) if st else None
    if m:
        return "%s+0x%x (%s)" % (chip_struct, off, m["name"])
    return "?"


def parse(tracefile, chip_struct, subs):
    txt = open(tracefile, encoding="utf-8", errors="replace").read().splitlines()
    out = []
    for line in txt:
        if "CALL of_property" not in line and "CALL of_find_property" not in line:
            continue
        m = re.search(r"0x([0-9a-f]+) CALL (\S+)\s+x0=.*?x1=\"([^\"]*)\"\s+x2=(\S+)", line)
        if not m:
            continue
        addr, fn, prop, x2 = m.groups()
        off = None
        mm = re.match(r"chip\+0x([0-9a-f]+)$", x2)
        if mm:
            off = int(mm.group(1), 16)
        out.append((prop, fn, off, addr))
    return out


if __name__ == "__main__":
    print("== PPS parse (oplus_pps_probe) ==")
    for prop, fn, off, addr in parse(RAW + "/trace_pps_probe.txt", "oplus_pps",
                                     [(0x888, "oplus_pps_config"), (0x938, "oplus_pps_limits")]):
        print("%-46s %-44s off=%-8s %s" % (prop, fn,
                                           ("0x%x" % off) if off is not None else "?",
                                           field_of("oplus_pps", off, [(0x888, "oplus_pps_config"),
                                                                       (0x938, "oplus_pps_limits")]) if off is not None else ""))
    print("== UFCS parse (oplus_ufcs_probe) ==")
    for prop, fn, off, addr in parse(RAW + "/trace_ufcs_probe.txt", "oplus_ufcs",
                                     [(0xe08, "oplus_ufcs_config"), (0xecc, "oplus_ufcs_limits")]):
        print("%-46s %-44s off=%-8s %s" % (prop, fn,
                                           ("0x%x" % off) if off is not None else "?",
                                           field_of("oplus_ufcs", off, [(0xe08, "oplus_ufcs_config"),
                                                                        (0xecc, "oplus_ufcs_limits")]) if off is not None else ""))
    print("== CPA parse (oplus_cpa_probe) ==")
    for prop, fn, off, addr in parse(RAW + "/trace_cpa_probe.txt", "oplus_cpa", []):
        print("%-46s %-44s off=%-8s %s" % (prop, fn,
                                           ("0x%x" % off) if off is not None else "?",
                                           field_of("oplus_cpa", off, []) if off is not None else ""))
