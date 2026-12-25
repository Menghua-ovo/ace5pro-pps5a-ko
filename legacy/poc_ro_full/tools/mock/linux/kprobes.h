/* Mock header for host-side syntax check only (not a kernel build). */
#ifndef _MOCK_LINUX_KPROBES_H
#define _MOCK_LINUX_KPROBES_H
#include <linux/types.h>
typedef unsigned int kprobe_opcode_t;
struct pt_regs { unsigned long regs[31]; unsigned long sp; unsigned long pc; unsigned long pstate; };
struct kprobe {
	const char *symbol_name;
	kprobe_opcode_t *addr;
	int (*pre_handler)(struct kprobe *p, struct pt_regs *regs);
};
int register_kprobe(struct kprobe *p);
void unregister_kprobe(struct kprobe *p);
#endif
