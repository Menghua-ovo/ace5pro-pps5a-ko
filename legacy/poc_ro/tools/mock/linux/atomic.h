/* Mock header for host-side syntax check only (not a kernel build). */
#ifndef _MOCK_LINUX_ATOMIC_H
#define _MOCK_LINUX_ATOMIC_H
#include <linux/types.h>
typedef struct { int counter; } atomic_t;
#define ATOMIC_INIT(i) { (i) }
static inline int atomic_read(const atomic_t *v) { return v->counter; }
static inline void atomic_inc(atomic_t *v) { v->counter++; }
static inline int atomic_cmpxchg_acquire(atomic_t *v, int old, int nw) { (void)v; (void)old; (void)nw; return 0; }
static inline void atomic_set_release(atomic_t *v, int i) { v->counter = i; }
#endif
