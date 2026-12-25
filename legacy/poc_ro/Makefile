# SPDX-License-Identifier: GPL-2.0
# OnePlus Ace 5 Pro (PKR110) 55W PPS — Phase 3-A read-only probe
#
# 说明：本机 WSL 目前没有 clang/lld，也没有可用的 Module.symvers，
# 因此无法在本机产出 .ko（见 phase3a_build_audit.md）。此 Makefile 供
# 具备 GKI 6.6 内核树 + LLVM 工具链的环境（或云端 CI）直接使用。

obj-m += pps55w_ro_probe.o

KDIR ?= /path/to/gki66-kernel-tree
PWD  := $(shell pwd)
ARCH ?= arm64

all:
	$(MAKE) -C $(KDIR) M=$(PWD) ARCH=$(ARCH) LLVM=1 modules

clean:
	$(MAKE) -C $(KDIR) M=$(PWD) ARCH=$(ARCH) LLVM=1 clean

.PHONY: all clean
