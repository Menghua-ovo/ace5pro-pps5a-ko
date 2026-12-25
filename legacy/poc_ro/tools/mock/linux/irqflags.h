/* Mock header for host-side syntax check only (not a kernel build). */
#ifndef _MOCK_LINUX_IRQFLAGS_H
#define _MOCK_LINUX_IRQFLAGS_H
#include <linux/types.h>
static inline void local_irq_save(unsigned long flags) { (void)flags; }
static inline void local_irq_restore(unsigned long flags) { (void)flags; }
#endif
