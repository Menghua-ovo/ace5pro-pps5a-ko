# SPDX-License-Identifier: GPL-2.0
# Phase 3-A2 minimal read-only probe
obj-m += pps55w_ro_min.o

KDIR ?= /path/to/gki66-kernel-tree
PWD  := $(shell pwd)
ARCH ?= arm64

all:
	$(MAKE) -C $(KDIR) M=$(PWD) ARCH=$(ARCH) LLVM=1 modules

clean:
	$(MAKE) -C $(KDIR) M=$(PWD) ARCH=$(ARCH) LLVM=1 clean

.PHONY: all clean
