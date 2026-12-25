/* Mock header for host-side syntax check only (not a kernel build). */
#ifndef _MOCK_LINUX_MODULEPARAM_H
#define _MOCK_LINUX_MODULEPARAM_H
#include <linux/types.h>
struct kernel_param { const char *name; void *arg; };
struct kernel_param_ops {
	int (*set)(const char *val, const struct kernel_param *kp);
	int (*get)(char *buffer, const struct kernel_param *kp);
};
#define module_param(name, type, perm) int __mock_p_##name
#define module_param_cb(name, ops, arg, perm) int __mock_cb_##name
#define MODULE_PARM_DESC(name, desc)
#endif
