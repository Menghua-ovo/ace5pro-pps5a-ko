# Phase 3-A 架构勘误 + 编译环境核查 + 只读探针源码与离线编译审计

- 结论：**探针源码完成、0 写指令静态审计通过、`.ko` 已在本机用 LLVM-18 + 6.6.118 内核树编译成功**；未定义符号 7 个全部落在 11 符号白名单内；`this_module` 大小 0x600；`__versions` 8 条（6 条与 assets CRC 逐比特一致，`register_kprobe`/`unregister_kprobe` 因本机无 `Module.symvers` 暂为 0）。
- 全程离线：未执行任何 `adb`、未碰手机、未改 `ace5pro-menghua-tool` 与 `ace5pro-dtbo-tweaker`、未安装任何软件或 pip 包（仅使用了 WSL 已有的 `/usr/lib/llvm-18` 与内核树）。
- 产出：`poc_ro/pps55w_ro_probe.c`、`poc_ro/Makefile`、`poc_ro/pps55w_ro_probe.ko`、`poc_ro/gki66_11sym.symvers`；证据：`raw/src_audit.txt`、`raw/crc_dump.txt`。

---

## 第 1 节：Step 0 编译工具链盘点

### 1.1 工具链（WSL Ubuntu-22.04）

| 工具 | 结果 |
| --- | --- |
| `clang` | **存在**：`/usr/lib/llvm-18/bin/clang`（Ubuntu clang 18.1.8），**不在 PATH 中** |
| `ld.lld` / `lld` | **存在**：`/usr/lib/llvm-18/bin/ld.lld`（LLD 18.1.8） |
| `llvm-objcopy` / `llvm-nm` / `llvm-readelf` | 存在（`/usr/lib/llvm-18/bin`） |
| `make` | GNU Make 4.3 |
| `gcc` | 11.4.0（x86_64 host，仅用于主机语法检查） |
| `aarch64-linux-gnu-gcc` | 不存在（不需要，走 LLVM=1） |

> 说明：首次盘点用 `command -v clang` 未命中（PATH 不含 `/usr/lib/llvm-18/bin`），后按目录复查发现 LLVM-18 完整可用，故直接用绝对 PATH 前缀完成编译。

### 1.2 内核源码树

```
<kernel-tree>
  Makefile: 6.6.118            .config: CONFIG_LOCALVERSION="-4k"、CC_IS_CLANG=y、
                                      CFI_CLANG=y、MODVERSIONS=y、MODULE_SIG=y（SIG_FORCE 未开）
  include/config/auto.conf、include/generated/{autoconf.h,utsrelease.h} 均存在
  scripts/mod/modpost、scripts/basic/fixdep、scripts/genksyms/genksyms 均已构建
  Module.symvers：0 字节；无 vmlinux / System.map
```

结论：**源码树可直接做外部模块编译**，唯一缺口是 `Module.symvers`（导致 modpost 无法给出 CRC）。

### 1.3 `assets/*.ko` 核对（`raw/crc_dump.txt`）

| 文件 | vermagic | `this_module` | `__versions` |
| --- | --- | --- | --- |
| `oplus_chg_v2.ko` | `6.6.118-android15-8-o-g8a14f9a22c9e-4k ...` | **0x600** | 408 |
| `oplus_gauge_i2c_rst.ko` / `qti_battery_debug.ko` / `ufcs_class.ko` | 同上 | 0x600 | 4 / 32 / 74 |
| `pps_core.ko` | `6.6.118-android15-8-g9bc34d5b0c79-abogki537459655-4k ...`（与设备 uname 一致） | 0x600 | 46 |

> vendor 模块 vermagic 与设备 `uname -r` 不一致却已加载；参考 `cvchg.ko`（vermagic `6.6.118-4k`、`__versions` 为 0）同样已加载 → 设备加载路径（KernelSU `ksud insmod`）会绕过 vermagic/CRC 校验。本探针仍按 11 符号 CRC 对齐，属保守做法。

### 1.4 11 符号 CRC

| 符号 | CRC | 来源 |
| --- | --- | --- |
| `__stack_chk_fail` | `0xf0fdf6cb` | assets |
| `_printk` | `0x92997ed8` | assets |
| `alt_cb_patch_nops` | `0xa65c6def` | assets |
| `kstrtoint` | `0x8c8569cb` | assets |
| `memcpy` | `0x4829a47e` | assets |
| `memset` | `0xdcb764ad` | assets |
| `module_layout` | `0x4e276f37` | assets |
| `param_ops_bool` | `0x327f4ed5` | assets |
| `param_ops_int` | `0xa8d76d3d` | assets |
| `register_kprobe` | **未知（本机无 symvers）** | 5 个 assets 均未引用 |
| `unregister_kprobe` | **未知（本机无 symvers）** | 同上 |

已尝试用内核树自带的 `scripts/genksyms/genksyms` 对 `<linux/kprobes.h>` 求 CRC，输出为空（genksyms 只对 EXPORT_SYMBOL 所在编译单元产出）；随后在**内核树内**编译了 `kernel/kprobes.o`（仅生成该构建产物，未改任何源码/配置）试图从 `__ksymtab/__kcrctab` 提取，但该对象使用 `.export_symbol` 节且未生成 `__kcrctab`，未能取到 CRC。**如实登记：这两个 CRC 仍需 `Module.symvers`（CI 或完整编译 vmlinux）补齐。**

---

## 第 2 节：只读探针源码与 Makefile

| 文件 | 说明 |
| --- | --- |
| `poc_ro/pps55w_ro_probe.c` | 单文件探针，623 行，SPDX `GPL-2.0` |
| `poc_ro/Makefile` | `obj-m += pps55w_ro_probe.o`，`KDIR` 指向 6.6.118 源码树，`ARCH=arm64 LLVM=1` |
| `poc_ro/gki66_11sym.symvers` | 11 符号 CRC 清单（9 项来自 assets，2 项 kprobe 暂为 0） |
| `poc_ro/tools/mock/linux/*.h` | 仅用于主机 `gcc -fsyntax-only` 的最小 mock 头 |

### 2.1 4 处 Phase 2 勘误的落地

| 勘误 | 源码实现 |
| --- | --- |
| 1. 64 位指针 + 去 `+0x0d0` | `for (i = 0; i < 0x200; i += 8) if (rd64(chip+i) == votable) votable_off = i;` |
| 2. `config` 偏移 | 扫描 `chip+0x800..0x1000`：`rd32(p)==11000 && rd32(p+8)∈{3000,5000}` |
| 3. `limits` 偏移 | `temp_num=+0x4c`、`normal=+0x70`、`high_current0=+0x88`（6 连读）、`over=+0xb4`、`hw_vbat=+0xc4`、`warm_vbat=+0xc8`、`tmo=+0xdc`、`ibat=+0xe0/+0xe4`；`limits = cfg + 0xb0` |
| 4. `vote_lock` 认知 | 回调内不取锁、不写 `votes[]`，仅 `READ_ONCE` 读 `num_votes/client_strs/votes[i]/effective_result/force_active` |

### 2.2 挂载点

| 符号 | 取参 | 说明 |
| --- | --- | --- |
| `oplus_pps_curr_vote_callback` | `x0=votable`、`x1=chip` | 首选，带 votable 做第一重锚点 |
| `oplus_pps_pdo_set` | `x0=chip` | 无 votable，靠 cfg+limits 指纹 |
| `oplus_pps_monitor_work` | `x0=work`，`chip = work - 0x190` | 兜底触发（`mon_probe=1`），同样过指纹 |
| `oplus_cpa_protocol_get_power` | `x0=cpa` | 捕获 `cpa`，读 `protocol_prio_table` |

### 2.3 参数与 stat 输出

- `force_bad_fp`（bool，0644）：置 1 时 `cfg += 4`，验证指纹门禁（应 `FP_FAIL`、`valid=0`）。
- `mon_probe`（bool，0644）：默认 1，可 `insmod mon_probe=0` 关闭兜底。
- `stat`（只读 0444）：15 行纯文本，字段顺序见 `MODULE_PARM_DESC`；指针只打印偏移或低 12 位。

### 2.4 主机语法检查

```
$ gcc -fsyntax-only -Wall -Wextra -I tools/mock pps55w_ro_probe.c
SYNTAX_OK
```

---

## 第 3 节：0 写指令静态审计（`raw/src_audit.txt`）

| 检查项 | 命中 |
| --- | --- |
| `WRITE_ONCE` / `atomic_set(`（非 release） | 0 / 0 |
| `copy_to_user` / `copy_from_user` / `probe_kernel_write` | 0 |
| `strcpy` / `strncpy` / `memmove` | 0 |
| `memset(` | 1（`memset(&s, 0, sizeof(s))`，本地栈） |
| `memcpy(` | 1（`memcpy(&s, &g_snap, sizeof(s))`，源为本模块静态、目的为本地栈） |
| 写目标指针 `*(...)=` | **0** |
| 目标字段赋值 `chip->x =` / `cpa->x =` / `votable->x =` | **0** |

全部赋值左值均为局部变量或本模块自有静态（`g_snap.*`、`g_cpa`、`g_chip`、`s.*`）。所有目标内存访问都是 `rd32()`/`rd64()`（`READ_ONCE(*(volatile ...))`）或 `kname_eq()` 的 `READ_ONCE(*(volatile char *))`。

> 说明：这是**源码级**审计；二进制级（反汇编逐条确认）未做符号执行，但模块内所有 store 的落点由源码唯一决定（本地栈/自有静态）。

---

## 第 4 节：编译结果与 ELF/符号/CRC 校验

### 4.1 编译命令与产物

```
PATH=/usr/lib/llvm-18/bin:$PATH make -C <6.6.118 树> M=<poc_ro> ARCH=arm64 LLVM=1 \
     KBUILD_MODPOST_WARN=1 KBUILD_EXTRA_SYMBOLS=<poc_ro>/gki66_11sym.symvers modules
```

产物：`poc_ro/pps55w_ro_probe.ko`（224,328 字节）、`.o`、`.mod.o`、`.mod.c`。

### 4.2 未定义符号（对照 11 符号白名单）

| 符号 | 在白名单 |
| --- | --- |
| `register_kprobe` | ✅ |
| `unregister_kprobe` | ✅ |
| `_printk` | ✅ |
| `memcpy` | ✅ |
| `__stack_chk_fail` | ✅ |
| `alt_cb_patch_nops` | ✅ |
| `param_ops_bool` | ✅ |
| `module_layout`（在 `this_module` 中，不计入 undefined） | ✅ |

**未定义符号 7 个，全部在白名单内，零新增**；`mutex_lock`/`strncmp`/`kmalloc`/`queue_work`/`register_kretprobe`/`kallsyms_lookup_name` 均未出现；`memset` 被编译器内联、`kstrtoint`/`param_ops_int` 未使用。

### 4.3 ELF 校验

| 项目 | 结果 |
| --- | --- |
| `this_module` 大小 | **0x600**（与 assets 一致） |
| vermagic | `6.6.118-4k SMP preempt mod_unload modversions aarch64`（内核树 LOCALVERSION；设备为 `6.6.118-android15-8-g9bc34d5b0c79-abogki537459655-4k`，与 vendor 模块/cvchg 情况相同） |
| `__versions` | 8 条：`__stack_chk_fail`、`_printk`、`alt_cb_patch_nops`、`memcpy`、`module_layout`、`param_ops_bool` 与 assets **逐比特一致**；`register_kprobe`、`unregister_kprobe` 为 `0x00000000` |
| 未定义符号 | 7（见上表） |

> 设备加载：`cvchg.ko`（无 `__versions`、vermagic 不匹配）可加载，说明 `ksud insmod` 会绕过版本校验；本 `.ko` 的 2 个 0 CRC 在 Phase 3-B 若被严格校验，可改用无 `__versions` 的构建或等 CI 补齐 symvers 后重编。

---

## 第 5 节：结论与下一步

1. **编译环境已具备**（LLVM-18 + 6.6.118 树），探针 `.ko` 已产出；唯一未闭环的是 `register_kprobe`/`unregister_kprobe` 的真实 CRC（本机无 `Module.symvers`）。
2. 建议 Phase 3-B 前二选一：① 用 `ksud insmod` 直接加载当前 `.ko`（与 cvchg 同路径，绕过 CRC）；② 先在 CI/完整编译中生成 `Module.symvers` 补齐 2 个 CRC 后重编，再加载。
3. **未验证项**：`mon_probe` 兜底的 `work-0x190` 偏移稳定性、`force_bad_fp` 实测是否如预期 `FP_FAIL`、`stat` 15 行实机内容、真机加载后的 `this_module` 校验。
4. 本轮到此停止：未进入 Phase 3-B（未插手机、未加载模块），等人工审查源码与 `.ko` 后再放行。
