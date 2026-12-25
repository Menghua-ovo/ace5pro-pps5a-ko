/* Mock header for host-side syntax check only (not a kernel build). */
#ifndef _MOCK_LINUX_STRING_H
#define _MOCK_LINUX_STRING_H
#include <linux/types.h>
void *memset(void *s, int c, size_t n);
void *memcpy(void *dst, const void *src, size_t n);
#endif
