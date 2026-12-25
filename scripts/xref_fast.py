# -*- coding: utf-8 -*-
"""快速 xref：一次性读入内存 + 手工解析 symtab/rela + 哈希表 + bisect 反查函数。
不调用 pyelftools 的 get_symbol，不做随机小 I/O。
"""
import sys, os, re, json, struct, time, bisect
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KO = "<data-dir>/assets/oplus_chg_v2.ko"
T0 = time.time()


def log(msg):
    print("[%6.2fs] %s" % (time.time() - T0, msg), flush=True)


class FastElf:
    def __init__(self, path):
        self.buf = open(path, "rb").read()
        self.sections = self._parse_shdrs()
        self.sec_by_name = {s["name"]: s for s in self.sections}
        self._parse_symtab()
        self._parse_relas()

    def _parse_shdrs(self):
        b = self.buf
        e_shoff = struct.unpack_from("<Q", b, 0x28)[0]
        e_shentsize = struct.unpack_from("<H", b, 0x3A)[0]
        e_shnum = struct.unpack_from("<H", b, 0x3C)[0]
        e_shstrndx = struct.unpack_from("<H", b, 0x3E)[0]
        raw = []
        for i in range(e_shnum):
            off = e_shoff + i * e_shentsize
            (name, typ, flags, addr, offset, size, link, info, align, entsize) = \
                struct.unpack_from("<IIQQQQIIQQ", b, off)
            raw.append({"i": i, "name_off": name, "type": typ, "flags": flags, "addr": addr,
                        "off": offset, "size": size, "link": link, "info": info,
                        "entsize": entsize})
        shstr = raw[e_shstrndx]
        strs = b[shstr["off"]:shstr["off"] + shstr["size"]]
        for s in raw:
            e = strs.find(b"\x00", s["name_off"])
            s["name"] = strs[s["name_off"]:e].decode("utf-8", "replace")
            s["data"] = b[s["off"]:s["off"] + s["size"]] if s["type"] != 8 else b""
        return raw

    def _parse_symtab(self):
        st = self.sec_by_name[".symtab"]
        strtab = self.sec_by_name[".strtab"]["data"]
        syms = []
        for i, (name_off, info, other, shndx, value, size) in enumerate(
                struct.iter_unpack("<IBBHQQ", st["data"])):
            e = strtab.find(b"\x00", name_off)
            syms.append({"i": i, "name": strtab[name_off:e].decode("utf-8", "replace"),
                         "type": info & 0xF, "bind": info >> 4, "shndx": shndx,
                         "value": value, "size": size})
        self.syms = syms
        self.funcs = sorted(
            [s for s in syms if s["type"] == 2 and s["size"] > 0 and s["shndx"] < len(self.sections)],
            key=lambda s: (s["shndx"], s["value"]))
        self.func_keys = [(s["shndx"], s["value"]) for s in self.funcs]
        self.func_by_sec = {}
        for s in self.funcs:
            self.func_by_sec.setdefault(s["shndx"], []).append(s)
        for v in self.func_by_sec.values():
            v.sort(key=lambda x: x["value"])
        self.func_vals = {k: [x["value"] for x in v] for k, v in self.func_by_sec.items()}

    def func_at(self, shndx, addr):
        arr = self.func_by_sec.get(shndx)
        if not arr:
            return None
        vals = self.func_vals[shndx]
        i = bisect.bisect_right(vals, addr) - 1
        if i >= 0 and arr[i]["value"] <= addr < arr[i]["value"] + arr[i]["size"]:
            return arr[i]
        return None

    def _parse_relas(self):
        # 所有 .rela.* 节，一次性解析并建 target 索引
        self.relas = {}
        self.target_index = {}
        for s in self.sections:
            if s["type"] != 4:  # SHT_RELA
                continue
            d = s["data"]
            arr = []
            for (r_off, r_info, r_addend) in struct.iter_unpack("<QQq", d):
                sym = r_info >> 32
                typ = r_info & 0xFFFFFFFF
                arr.append((r_off, typ, sym, r_addend))
            self.relas[s["name"]] = arr
            # 被重定位的节（sh_info 指向目标节索引）
            relocated_sec = s["name"].replace(".rela", "", 1)  # .rela.text -> .text
            for (r_off, typ, sym, r_addend) in arr:
                sy = self.syms[sym]
                if sy["shndx"] in (0, 0xFFF1) or sy["shndx"] >= len(self.sections):
                    continue
                toff = sy["value"] + r_addend
                idx = self.target_index.setdefault(sy["shndx"], {})
                idx.setdefault(toff, []).append((relocated_sec, r_off, typ, sy["name"]))
        log("parsed %d rela sections, %d relocs, %d funcs" % (
            len(self.relas), sum(len(v) for v in self.relas.values()), len(self.funcs)))


def find_strings(buf, needle):
    b = needle.encode() + b"\x00"
    out, start = [], 0
    while True:
        i = buf.find(b, start)
        if i < 0:
            break
        out.append(i)
        start = i + 1
    return out


def main():
    fe = FastElf(KO)
    log("loaded")
    needles = sys.argv[1:]
    result = {}
    for needle in needles:
        hits = []
        for s in fe.sections:
            if s["type"] != 1 or not (s["flags"] & 2):  # PROGBITS & ALLOC
                continue
            if s["name"].startswith(".text") or s["name"].startswith(".init.text"):
                continue
            for off in find_strings(s["data"], needle):
                idx = fe.target_index.get(s["i"], {})
                for k in range(0, len(needle) + 1):
                    for (rsec, r_off, typ, symname) in idx.get(off + k, []):
                        hits.append({"str_sec": s["name"], "str_off": off, "delta": k,
                                     "reloc_sec": rsec, "insn_off": r_off,
                                     "reloc_type": typ, "sym": symname})
        # 把 insn_off 映射到函数（按重定位所在节）
        out = []
        seen = set()
        for h in hits:
            secname = h["reloc_sec"]
            sec = fe.sec_by_name.get(secname)
            fn = fe.func_at(sec["i"], h["insn_off"]) if sec else None
            which = secname if fn else None
            key = (h["insn_off"], h["reloc_type"], fn["name"] if fn else None)
            if key in seen:
                continue
            seen.add(key)
            out.append({**h, "func": fn["name"] if fn else None,
                        "func_addr": fn["value"] if fn else None, "text_sec": which})
        result[needle] = out
        print("== %-46s xrefs=%d" % (needle, len(out)))
        for h in out:
            print("   str@%s+0x%x delta=%d insn=0x%06x type=%d -> %s" % (
                h["str_sec"], h["str_off"], h["delta"], h["insn_off"], h["reloc_type"],
                h["func"]))
    fn = "<data-dir>/xref_fast.json"
    json.dump(result, open(fn, "w"), ensure_ascii=False, indent=1)
    log("done")


if __name__ == "__main__":
    main()
