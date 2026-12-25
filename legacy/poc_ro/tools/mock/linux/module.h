/* Mock header for host-side syntax check only (not a kernel build). */
#ifndef _MOCK_LINUX_MODULE_H
#define _MOCK_LINUX_MODULE_H
#include <linux/types.h>
#define __init
#define __exit
#define module_init(fn) int __mock_init_##fn(void) { return fn(); }
#define module_exit(fn) void __mock_exit_##fn(void) { fn(); }
#define MODULE_LICENSE(s)
#define MODULE_DESCRIPTION(s)
#define MODULE_AUTHOR(s)
#define MODULE_VERSION(s)
#endif
