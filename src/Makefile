# SPDX-License-Identifier: GPL-2.0
# Phase 4-A controlled reversible write PoC
obj-m += pps55w_rw_poc.o

KDIR ?= /path/to/gki66-kernel-tree
PWD  := $(shell pwd)
ARCH ?= arm64

all:
	$(MAKE) -C $(KDIR) M=$(PWD) ARCH=$(ARCH) LLVM=1 modules

clean:
	$(MAKE) -C $(KDIR) M=$(PWD) ARCH=$(ARCH) LLVM=1 clean

.PHONY: all clean
