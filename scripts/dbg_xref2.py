import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf
fe = FastElf("<data-dir>/assets/oplus_chg_v2.ko")
for s in fe.sections:
    if s["type"] == 4:
        tgt = fe.sections[s["info"]]["name"] if s["info"] < len(fe.sections) else "?"
        n = len(fe.target_index.get(s["info"], {}))
        print("%-40s -> info=%d (%s) relocs=%d index_keys=%d" % (s["name"], s["info"], tgt, len(fe.relas[s["name"]]), n))
# 查看 .rela.text 中前若干条针对 rodata 的符号
s = fe.sec_by_name[".rela.text"]
cnt = 0
for (r_off, typ, sym, addend) in fe.relas[".rela.text"][:200000]:
    sy = fe.syms[sym]
    if sy["shndx"] == fe.sec_by_name[".rodata.str1.1"]["i"]:
        print("sample", hex(r_off), typ, sy["name"], hex(sy["value"]), hex(addend))
        cnt += 1
        if cnt > 10: break
print("reloc types histogram (rela.text):")
import collections
c = collections.Counter(t for (_, t, _, _) in fe.relas[".rela.text"])
print(c.most_common(12))
