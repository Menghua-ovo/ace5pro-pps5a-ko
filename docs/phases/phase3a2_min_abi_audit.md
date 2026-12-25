# Phase 3-A2 最小探针 ABI 硬门禁审计（stack_canary / gki_defconfig 对齐 / 单探针重编）

- 结论：**7 项硬门禁全部 PASS**。最小单探针 `pps55w_ro_min.ko` 已用「设备同源配置」（`gki_defconfig` + `CONFIG_DEBUG_INFO_BTF_MODULES=y`）重编，`cleanup_module` 重定位回到 **0x5b8**（与 `assets/pps_core.ko`、`assets/oplus_chg_v2.ko` 一致），`stack_canary` 偏移 **1568** 与设备实值一致。
- 全程离线：未执行 `adb`、未碰手机、未改 `<kernel-tree>/...` 原目录（只做 `cp -a` 复制）、未碰两个仓库、未安装任何软件/包。
- **环境说明**：本 WSL 的 `/tmp` 在两次命令之间会被清理（实测 `/tmp/kt_pps55w_gki66` 与 `/tmp/fake_pahole.sh` 在下一轮命令中消失），因此构建副本放在持久路径 `<gki66-kernel-tree>`（内容与 `/tmp` 方案等价，原内核树零修改）。

---

## 第 1 节：Step 0 — 设备 `stack_canary` 偏移与 `pahole` 探测

### 1.1 `assets/*.ko` 的 `mrs x?, sp_el0` → `ldr x?, [x?, #imm]` 扫描

方法：扫描 `.text`，匹配 `(word & 0xFFFFFFE0) == 0xD5384100`（`MRS Xt, SP_EL0`），随后 1–2 条指令内找 `LDR (imm, 64-bit)` 且基址寄存器相同者，统计立即数分布。

| 文件 | 命中数 | 偏移直方图 |
| --- | --- | --- |
| `pps_core.ko` | 7 | **1568 (0x620)** ×7（唯一值） |
| `oplus_chg_v2.ko` | 3560 | **1568 (0x620)** ×3560（唯一值） |

**设备真实 `stack_canary` 偏移 = 1568（0x620）**，与 Phase 3-A 编译时 `.cmd` 的 `-mstack-protector-guard-offset=1568` 一致。

### 1.2 `pahole` 探测

```
$ command -v pahole   → (not found)
$ pahole --version    → bash: pahole: command not found
```

WSL 未安装 `pahole` → 按任务书约定使用 `<local-path>/fake_pahole.sh`（仅 `--version` 输出 `v1.25`），通过 `PAHOLE=...` 命令行参数传给 make（注意：`Makefile` 内 `PAHOLE = pahole` 会覆盖环境变量，必须作为 make 命令行参数传入才能生效）。

---

## 第 2 节：`<gki66-kernel-tree>` 配置核对

### 2.1 配置流程

```
cp -a <原内核树> <gki66-kernel-tree>
rm .config include/config include/generated arch/arm64/include/generated Module.symvers
make ARCH=arm64 LLVM=1 PAHOLE=<local-path>/fake_pahole.sh gki_defconfig
scripts/config -d RUST -d MODULE_SIG_PROTECT -d MODULE_SIG_ALL -m KUNIT -d SCHED_CLASS_EXT -d SLIM_SCHED
make ARCH=arm64 LLVM=1 PAHOLE=<local-path>/fake_pahole.sh olddefconfig
make ARCH=arm64 LLVM=1 PAHOLE=<local-path>/fake_pahole.sh modules_prepare   （部分失败，见 2.4）
```

`CONFIG_PAHOLE_VERSION=125`（fake pahole v1.25 生效）。

### 2.2 `include/generated/autoconf.h` 核对输出

```
OK CONFIG_DEBUG_INFO_BTF
OK CONFIG_DEBUG_INFO_BTF_MODULES
OK CONFIG_CFI_CLANG
OK CONFIG_SHADOW_CALL_STACK
OK CONFIG_MODVERSIONS
OK CONFIG_KUNIT_MODULE
absent_ok CONFIG_CFI_PERMISSIVE
absent_ok CONFIG_ARM64_BTI_KERNEL
absent_ok CONFIG_SCHED_CLASS_EXT
absent_ok CONFIG_SLIM_SCHED
absent_ok CONFIG_RUST
```

### 2.3 `include/generated/asm-offsets.h`

```
18:#define TSK_STACK_CANARY 1568 /* offsetof(struct task_struct, stack_canary) */
```

与 Step 0 提取的设备实值 **1568 完全一致** ✅（`UTS_RELEASE "6.6.118-4k"`）。

### 2.4 说明：`modules_prepare` 的 `resolve_btfids` 失败

`modules_prepare` 在 `tools/bpf/resolve_btfids` 处因缺 `libelf.h` 失败（未安装 `libelf-dev`，按红线不装包）；但 `autoconf.h` / `asm-offsets.h` / `auto.conf` 已生成，外部模块 `make M=... modules` 可正常编译（BTF 生成步骤因无 vmlinux 自动跳过：`Skipping BTF generation ... due to unavailability of vmlinux`）。

### 2.5 `Module.symvers`

用 `poc_ro_min/gki66_11sym.symvers`（11 符号，9 个与 assets 逐比特一致 + `register_kprobe=0x0472cf3b` / `unregister_kprobe=0xeb78b1ed` 取自 `abi.stg`）覆盖副本的 `Module.symvers`。

---

## 第 3 节：7 项离线硬门禁（`scripts/verify_min.py`）

```
== 7 项硬门禁 ==
1_this_module_0x600              PASS
2_init_module_0x188              PASS
3_cleanup_module_0x5b8           PASS
4_kcfi_0x36b1c5a6                PASS
5_note_property_0x02000000       PASS
6_guard_offset_1568              PASS
7a_undef_within_whitelist        PASS
7b_versions_nonzero_and_match    PASS
7c_source_zero_target_write      PASS
ALL_PASS: True
undef(7): __stack_chk_fail, _printk, alt_cb_patch_nops, memcpy, param_ops_bool, register_kprobe, unregister_kprobe
versions(8): __stack_chk_fail=0xf0fdf6cb _printk=0x92997ed8 alt_cb_patch_nops=0xa65c6def memcpy=0x4829a47e
             module_layout=0x4e276f37 param_ops_bool=0x327f4ed5 register_kprobe=0x0472cf3b unregister_kprobe=0xeb78b1ed
kcfi=0x36b1c5a6 guard=1568 note=['02000000']
```

| 项目 | 结果 |
| --- | --- |
| 产物 | `poc_ro_min/pps55w_ro_min.ko`，**206,768 字节** |
| SHA-256 | `b2696e4a3aac3f636da1e8ddc0be243fa103d17954a8ac5799e5c88c79a81eed` |
| vermagic | `6.6.118-4k SMP preempt mod_unload modversions aarch64` |
| 未定义符号 | 7 个（全部在白名单内，无 `mutex_lock/strncmp/kmalloc/queue_work/kretprobe/kallsyms_lookup_name`） |
| `__versions` | 8 条，全部非零，与 assets/abi.stg 逐比特一致 |
| 探针符号 | 模块字符串中仅 `oplus_pps_curr_vote_callback` 一个（无 `oplus_cpa_*`、`puc_strategy`） |

---

## 第 4 节：`pps55w_ro_min.c` 0 写指令审计与结构

| 检查项 | 命中 |
| --- | --- |
| `WRITE_ONCE` / `copy_to_user` / `probe_kernel_write` | 0 / 0 / 0 |
| 目标指针赋值 `*(...)=` | **0** |
| 目标字段赋值 `chip->x =` / `cpa->x =` / `votable->x =` | **0** |
| `memset(` | 1（`memset(&s, 0, sizeof(s))`，本地栈） |
| `memcpy(` | 1（`memcpy(&s, &g_snap, sizeof(s))`，源为本模块静态、目的为本地栈） |

**源码结构（相对上一版的最小化）**

| 项目 | 上一版 `poc_ro` | 本版 `poc_ro_min` |
| --- | --- | --- |
| kprobe 数 | 4（cb / pdo / mon / cpa） | **1**（仅 `oplus_pps_curr_vote_callback`） |
| `chip+0x7f0` `puc_strategy` 解引用 | 有 | **已移除** |
| cpa / monitor_work / pdo_set | 有 | **已移除** |
| 只读窗口 | 锚点 0x00..0x200；cfg 0x800..0x980；limits ≤0xcb0 | 同（保留） |
| 负向开关 | `force_bad_fp` | `force_bad_fp`（保留） |
| stat 输出 | 15 行 | 8 行（精简） |

**说明**：`take_snap()` 仍保留第一重锚点（`votable` 64 位指针搜索）、`config/limits` 强指纹（≥4 字段）与 `force_bad_fp` 负向测试；`take_vot()` 仅读 `num_votes`/`MAX_VOTER`/`enabled`/`value`/`effective_result`/`force_active`，字符串比较走 `kptr_valid`（不要求对齐、拦截 ERR_PTR）。

**Phase 3-A2 门禁**：7 项全绿，本轮到此停止；未插手机、未执行任何 `adb`；等你审查后决定是否上真机跑 Phase 3-B2。
