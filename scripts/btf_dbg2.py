import sys, os, struct, binascii
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elftools.elf.elffile import ELFFile
KO = "<data-dir>/assets/oplus_chg_v2.ko"
e = ELFFile(open(KO, "rb"))
s = e.get_section_by_name(".BTF")
d = s.data()
print("sec hdr addr/off/size", hex(s["sh_addr"]), hex(s["sh_offset"]), s["sh_size"])
print(binascii.hexlify(d[:64]).decode())
for i in range(0, 64, 16):
    print("%04x" % i, binascii.hexlify(d[i:i+16]).decode(), repr(d[i:i+16]))
print("at 339760:", repr(d[339760:339820]))
print("magic/ver/flags/hdr_len", struct.unpack_from("<HBBI", d, 0))
print("u32s at 8..24:", struct.unpack_from("<IIII", d, 8))
