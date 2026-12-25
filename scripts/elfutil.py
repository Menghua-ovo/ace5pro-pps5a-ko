# -*- coding: utf-8 -*-
"""轻量 ELF/BTF/ARM64 工具（仅用标准库 + pyelftools）。"""
import struct
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from elftools.elf.sections import SymbolTableSection

SHT_NOBITS = "SHT_NOBITS"


class Ko:
    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        self.e = ELFFile(self.f)
        self.sections = {}
        self.sec_list = []
        for i, s in enumerate(self.e.iter_sections()):
            self.sections[s.name] = s
            self.sec_list.append(s)
        self.symtab = self.e.get_section_by_name(".symtab")
        self.syms = []
        for i, sym in enumerate(self.symtab.iter_symbols()):
            self.syms.append({
                "i": i, "name": sym.name, "type": sym["st_info"]["type"],
                "bind": sym["st_info"]["bind"], "value": sym["st_value"],
                "size": sym["st_size"], "shndx": sym["st_shndx"],
            })
        # text 段函数索引
        self.funcs = [s for s in self.syms
                      if s["type"] == "STT_FUNC" and s["size"] > 0
                      and s["shndx"] not in ("SHN_UNDEF", "SHN_ABS")]
        self.funcs.sort(key=lambda s: (s["shndx"], s["value"]))
        # 每个 section 内的函数表
        self.func_by_sec = {}
        for s in self.funcs:
            self.func_by_sec.setdefault(s["shndx"], []).append(s)

    def secdata(self, name):
        s = self.sections[name]
        return s.data()

    def secname_of(self, shndx):
        try:
            return self.sec_list[shndx].name
        except Exception:
            return str(shndx)

    def func_at(self, shndx, addr):
        for s in self.func_by_sec.get(shndx, []):
            if s["value"] <= addr < s["value"] + s["size"]:
                return s
        return None

    def relocs(self, secname):
        """返回 [(r_offset, type, sym_name, sym_shndx, addend)]"""
        rs = self.sections.get(secname)
        if rs is None:
            return []
        st = self.e.get_section(rs["sh_link"])
        out = []
        for r in rs.iter_relocations():
            sym = st.get_symbol(r["r_info_sym"])
            out.append({
                "off": r["r_offset"], "type": r["r_info_type"],
                "sym": sym.name, "sym_shndx": sym["st_shndx"],
                "sym_val": sym["st_value"], "addend": r["r_addend"],
            })
        return out

    def target(self, r):
        """重定位目标 (shndx, offset)；对未定义符号返回 (None, 0)。"""
        if r["sym_shndx"] in ("SHN_UNDEF", "SHN_ABS"):
            return None, 0
        return r["sym_shndx"], r["sym_val"] + r["addend"]


def find_string(data, needle):
    """在 section 字节里找以 NUL 结尾的字符串，返回全部起始偏移。"""
    b = needle.encode() + b"\x00"
    out, start = [], 0
    while True:
        i = data.find(b, start)
        if i < 0:
            break
        out.append(i)
        start = i + 1
    return out


# ------------------------- ARM64 轻量解码 -------------------------
def sext(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


REG = ["x%d" % i for i in range(31)] + ["sp"]
REG32 = ["w%d" % i for i in range(31)] + ["wzr"]


def disasm(word, addr):
    """返回 (助记符, 操作数字符串, 控制流目标或 None)。仅覆盖本审计需要的指令。"""
    if word == 0xD503201F:
        return "nop", "", None
    if word == 0xD65F03C0:
        return "ret", "", None
    # ADRP
    if (word & 0x9F000000) == 0x90000000:
        rd = word & 0x1F
        immlo = (word >> 29) & 0x3
        immhi = (word >> 5) & 0x7FFFF
        imm = sext((immhi << 2) | immlo, 21) << 12
        return "adrp", "%s, 0x%x" % (REG[rd], (addr & ~0xFFF) + imm), None
    # ADR
    if (word & 0x9F000000) == 0x10000000:
        rd = word & 0x1F
        immlo = (word >> 29) & 0x3
        immhi = (word >> 5) & 0x7FFFF
        imm = sext((immhi << 2) | immlo, 21)
        return "adr", "%s, 0x%x" % (REG[rd], addr + imm), None
    # ADD/SUB (immediate)
    if (word & 0x1F800000) in (0x11000000, 0x91000000):
        is64 = bool(word & 0x80000000)
        sub = bool(word & 0x40000000)
        sh = (word >> 22) & 1
        imm12 = (word >> 10) & 0xFFF
        rn = (word >> 5) & 0x1F
        rd = word & 0x1F
        imm = imm12 << (12 if sh else 0)
        r = (REG if is64 else REG32)
        return ("sub" if sub else "add"), "%s, %s, #0x%x" % (r[rd], r[rn], imm), None
    # ADD/SUB (shifted register)
    if (word & 0x1F200000) in (0x0B000000, 0x4B000000):
        is64 = bool(word & 0x80000000)
        sub = bool(word & 0x40000000)
        shift = (word >> 22) & 3
        rm = (word >> 16) & 0x1F
        rn = (word >> 5) & 0x1F
        rd = word & 0x1F
        r = (REG if is64 else REG32)
        return ("sub" if sub else "add"), "%s, %s, %s%s" % (
            r[rd], r[rn], r[rm], [", lsl #0", ", lsl #0", ", lsr #0", ", asr #0"][0] if False else ""), None
    # MOV (register)  alias of ORR rd, xzr, rm
    if (word & 0xFFE0FFE0) in (0xAA0003E0, 0x2A0003E0):
        is64 = (word & 0x80000000) != 0
        rm = (word >> 16) & 0x1F
        rd = word & 0x1F
        r = REG if is64 else REG32
        return "mov", "%s, %s" % (r[rd], r[rm]), None
    # MOVZ / MOVN / MOVK
    if (word & 0x1F800000) in (0x12800000, 0x52800000, 0x72800000):
        opc = (word >> 29) & 3
        is64 = bool(word & 0x80000000)
        hw = (word >> 21) & 3
        imm16 = (word >> 5) & 0xFFFF
        rd = word & 0x1F
        r = REG if is64 else REG32
        mn = {0: "movn", 2: "movz", 3: "movk"}.get(opc, "mov?")
        return mn, "%s, #0x%x%s" % (r[rd], imm16, (", lsl #%d" % (hw * 16)) if hw else ""), None
    # LDR/STR (unsigned offset)
    if (word & 0x3B000000) == 0x39000000:
        size = (word >> 30) & 3
        opc = (word >> 22) & 3
        imm12 = (word >> 10) & 0xFFF
        rn = (word >> 5) & 0x1F
        rt = word & 0x1F
        off = imm12 << size
        base = ["w", "w", "w", "x"][size]
        rname = ["b", "h", "s", "d"][size]
        if opc == 0:
            mn = "str"
            rt_s = "%s%d" % (base, rt)
        elif opc == 1:
            mn = "ldr"
            rt_s = "%s%d" % (base, rt)
        elif opc == 2:
            mn = "ldr"
            rt_s = "%s%d" % (base, rt)
            if size == 3:
                mn = "prfm"
        else:
            mn = "ldrs"
            rt_s = "%s%d" % ("w" if size == 3 else "x", rt)
        return mn, "%s, [%s, #0x%x]" % (rt_s, REG[rn], off), None
    # LDR/STR (pre/post index / register offset) - 仅标注
    if (word & 0x3B200C00) == 0x38000400 or (word & 0x3B200C00) == 0x38000C00:
        return "ldr/str(reg)", "0x%08x" % word, None
    if (word & 0x3B200000) in (0x38000000, 0x38000400, 0x38000800, 0x38000C00):
        return "ldr/str(idx)", "0x%08x" % word, None
    # STP/LDP
    if (word & 0x3E000000) == 0x28000000:
        is64 = bool(word & 0x80000000)
        op = "ldp" if (word & 0x00400000) else "stp"
        rt = word & 0x1F
        rn = (word >> 5) & 0x1F
        rt2 = (word >> 10) & 0x1F
        imm7 = sext((word >> 15) & 0x7F, 7) * (8 if is64 else 4)
        mode = ["post", "offset", "pre"][(word >> 23) & 3] if ((word >> 23) & 3) < 3 else "?"
        r = REG if is64 else REG32
        return op, "%s, %s, [%s, #%d] %s" % (r[rt], r[rt2], REG[rn], imm7, mode), None
    # B / BL
    if (word & 0xFC000000) in (0x14000000, 0x94000000):
        imm26 = sext(word & 0x03FFFFFF, 26) << 2
        tgt = addr + imm26
        return ("bl" if (word & 0x80000000) else "b"), "0x%x" % tgt, tgt
    # B.cond
    if (word & 0xFF000010) == 0x54000000:
        cond = word & 0xF
        imm19 = sext((word >> 5) & 0x7FFFF, 19) << 2
        tgt = addr + imm19
        cn = ["eq", "ne", "cs", "cc", "mi", "pl", "vs", "vc", "hi", "ls", "ge", "lt", "gt", "le", "al", "nv"][cond]
        return "b." + cn, "0x%x" % tgt, tgt
    # CBZ / CBNZ
    if (word & 0x7E000000) == 0x34000000:
        is64 = bool(word & 0x80000000)
        op = "cbnz" if (word & 0x01000000) else "cbz"
        rt = word & 0x1F
        imm19 = sext((word >> 5) & 0x7FFFF, 19) << 2
        tgt = addr + imm19
        r = REG if is64 else REG32
        return op, "%s, 0x%x" % (r[rt], tgt), tgt
    # SUBS (immediate) -> cmp
    if (word & 0x1F800000) in (0x71000000, 0xF1000000):
        is64 = bool(word & 0x80000000)
        imm12 = (word >> 10) & 0xFFF
        rn = (word >> 5) & 0x1F
        rd = word & 0x1F
        r = REG if is64 else REG32
        if rd == 31:
            return "cmp", "%s, #0x%x" % (r[rn], imm12), None
        return "subs", "%s, %s, #0x%x" % (r[rd], r[rn], imm12), None
    # SUBS (shifted register) -> cmp
    if (word & 0x1F200000) in (0x6B000000, 0xEB000000):
        is64 = bool(word & 0x80000000)
        rm = (word >> 16) & 0x1F
        rn = (word >> 5) & 0x1F
        rd = word & 0x1F
        r = REG if is64 else REG32
        if rd == 31:
            return "cmp", "%s, %s" % (r[rn], r[rm]), None
        return "subs", "%s, %s, %s" % (r[rd], r[rn], r[rm]), None
    # LDR (literal)
    if (word & 0x3B000000) == 0x18000000:
        is64 = bool(word & 0x40000000)
        rt = word & 0x1F
        imm19 = sext((word >> 5) & 0x7FFFF, 19) << 2
        return "ldr", "%s, 0x%x" % (REG[rt] if is64 else REG32[rt], addr + imm19), None
    # RET variants
    if (word & 0xFFFFFC1F) == 0xD65F0000:
        return "ret", REG[(word >> 5) & 0x1F], None
    return ".word", "0x%08x" % word, None
