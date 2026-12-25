# -*- coding: utf-8 -*-
"""校验 pps55w_ro_probe.ko 的未定义符号是否严格落在 11 符号白名单内。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xref_fast import FastElf

KO = "<data-dir>/poc_ro/pps55w_ro_probe.ko"
WHITE = {"__stack_chk_fail", "_printk", "alt_cb_patch_nops", "kstrtoint", "memcpy", "memset",
         "module_layout", "param_ops_bool", "param_ops_int", "register_kprobe", "unregister_kprobe"}
BAN = {"mutex_lock", "mutex_unlock", "strncmp", "kmalloc", "kfree", "queue_work",
       "schedule_work", "register_kretprobe", "unregister_kretprobe", "kallsyms_lookup_name",
       "printk", "copy_to_user", "copy_from_user", "probe_kernel_write", "probe_kernel_read"}
fe = FastElf(KO)
und = sorted({s["name"] for s in fe.syms if s["shndx"] == 0 and s["name"]})
print("undefined:", len(und))
for u in und:
    print("  %-24s white=%s banned=%s" % (u, u in WHITE, u in BAN))
extra = [u for u in und if u not in WHITE]
print("outside whitelist:", extra)
print("banned hits:", [u for u in und if u in BAN])
tm = fe.sec_by_name[".gnu.linkonce.this_module"]
print("this_module size: 0x%x" % tm["size"])
