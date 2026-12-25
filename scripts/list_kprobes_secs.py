import sys
sys.path.insert(0, '<data-dir>/scripts')
from elftools.elf.elffile import ELFFile
p = '<kernel-tree>/kernel/kprobes.o'
e = ELFFile(open(p, 'rb'))
for s in e.iter_sections():
    print("%-28s type=%-14s size=%-8d flags=0x%x" % (s.name, s['sh_type'], s['sh_size'], s['sh_flags']))
