# Phase 3-B 崩溃根因离线比对（RCA）

- 结论：**已实证一处 ABI 级断裂**——本模块的 `struct module` 布局与设备内核不一致（`cleanup_module` 重定位 **0x5a8**，设备模块为 **0x5b8**），根因是本地内核树 `.config` 缺少 `CONFIG_DEBUG_INFO_BTF_MODULES`（设备为 `y`），而该选项在 `struct module` 的 `exit` 之前插入 0x10 字节（`btf_data_size` + `btf_data`）。同时 `module_layout` 的 CRC 被我们强制写成设备的 `0x4e276f37`，导致加载器的 CRC 校验**没有拦住**这个不匹配。
- 其余 ABI 项（BTI/PAC、kCFI 哈希、`alt_cb_patch_nops` 的 cpucap、`this_module` 大小）三方一致。
- 全程离线：未执行 `adb`、未改源码、未重编、未碰手机、未动内核树与两个仓库。

---

## 第 1 节：`.config` ABI 逐项对拍与 `.pps55w_ro_probe.o.cmd` 实际编译标志

### 1.1 17 项 ABI 关键开关（设备 `raw/config.txt` vs 内核树 `.config`）

| 配置项 | 设备 | 内核树 | 差异 |
| --- | --- | --- | --- |
| `CONFIG_ARM64_BTI_KERNEL` | not set | not set | 同 |
| `CONFIG_CC_HAS_BRANCH_PROT_PAC_RET_BTI` | y | y | 同 |
| `CONFIG_ARM64_PTR_AUTH_KERNEL` | y | y | 同 |
| `CONFIG_SHADOW_CALL_STACK` | y | y | 同 |
| `CONFIG_DYNAMIC_SCS` | y | y | 同 |
| `CONFIG_CFI_CLANG` | y | y | 同 |
| `CONFIG_CFI_PERMISSIVE` | not set | not set | 同 |
| `CONFIG_CFI_ICALL_NORMALIZE_INTEGERS` | 未出现 | 未出现 | 同 |
| `CONFIG_KPROBES_ON_FTRACE` | 未出现 | 未出现 | 同 |
| `CONFIG_FTRACE_MCOUNT_USE_PATCHABLE_FUNCTION_ENTRY` | 未出现 | 未出现 | 同 |
| `CONFIG_DYNAMIC_FTRACE_WITH_ARGS` | 未出现 | 未出现 | 同 |
| `CONFIG_LTO_CLANG_THIN` | not set | not set | 同 |
| `CONFIG_LTO_CLANG_FULL` | not set | not set | 同 |
| `CONFIG_UBSAN` | y | y | 同 |
| `CONFIG_UBSAN_BOUNDS` | y | y | 同 |
| `CONFIG_KUNIT` | m | m | 同 |
| `CONFIG_MODULE_REL_CRCS` | 未出现 | 未出现 | 同 |

**17 项全部一致（diff=0）**——所以问题不在这些 ABI 开关上。

### 1.2 全量 config 差异（25 项）中的关键项

设备 6,178 键 / 树 6,167 键，差异 25 项。与本次崩溃直接相关的是：

| 配置项 | 设备 | 内核树 | 影响 |
| --- | --- | --- | --- |
| `CONFIG_DEBUG_INFO_BTF` | y | 未出现 | 设备内核带 BTF |
| `CONFIG_DEBUG_INFO_BTF_MODULES` | **y** | **未出现** | **`struct module` 在 `exit` 前多出 0x10 字节（`btf_data_size`+`btf_data`）** |
| `CONFIG_MODULE_ALLOW_BTF_MISMATCH` | y | 未出现 | 设备侧 BTF 相关 |
| `CONFIG_TRIM_UNUSED_KSYMS` | y | not set | 符号裁剪策略不同 |
| `CONFIG_CC_VERSION_TEXT` | clang **18.0.0** (Android 11368308) | clang **18.1.8** (Ubuntu) | 编译器次版本不同 |
| `CONFIG_AS_VERSION` / `CONFIG_CLANG_VERSION` / `CONFIG_LLD_VERSION` | 180000 | 180108 | 同上 |
| `CONFIG_ARCH_WANTS_DYNAMIC_TASK_STRUCT`、`CONFIG_GKI_DYNAMIC_TASK_STRUCT_SIZE`、`CONFIG_GKI_TASK_STRUCT_VENDOR_SIZE_MAX=1024` | y / y / 1024 | 未出现 | 厂商 GKI 任务结构体补丁（树不是设备同源配置） |
| `CONFIG_HMBIRD_SCHED` | y | 未出现 | 厂商调度 |
| `CONFIG_SCHED_CLASS_EXT` / `CONFIG_SLIM_SCHED` / `CONFIG_EXT_GROUP_SCHED` | 未出现 | y | 调度选项不同 |
| `CONFIG_PAHOLE_*`、`CONFIG_PROBE_EVENTS_BTF_ARGS`、`CONFIG_UAPI_HEADER_TEST` | 有 | 无 | BTF 工具链相关 |

**判断**：本地内核树是一份**通用的 oneplus sm8750 6.6.118 源码树**，其 `.config` 与设备实际构建配置**不同源**（缺厂商 GKI/BTF 选项）；`CONFIG_DEBUG_INFO_BTF_MODULES` 的有无直接改变 `struct module` 布局。

### 1.3 `.pps55w_ro_probe.o.cmd` 实际编译标志

| 标志 | 值 |
| --- | --- |
| `--target` | `aarch64-linux-gnu` |
| `-mbranch-protection` | **`pac-ret`**（无 `bti`） |
| `-fsanitize` | `array-bounds`、`kcfi`、`local-bounds`（UBSAN trap 生效） |
| `-ffixed-x18` | 有 |
| `-mstack-protector-guard` | `sysreg`、`reg=sp_el0`、`offset=1568` |
| `-fstack-protector` | `strong` |

---

## 第 2 节：三个 `.ko` 的 ELF ABI 对照表

| 项目 | `pps55w_ro_probe.ko` | `pps_core.ko`（设备） | `oplus_chg_v2.ko`（设备） | 判定 |
| --- | --- | --- | --- | --- |
| `.note.gnu.property`（AARCH64_FEATURE_1_AND） | `0x02000000`（PAC=1, BTI=0） | `0x02000000` | `0x02000000` | ✅ 一致 |
| `.gnu.linkonce.this_module` 大小 | `0x600` | `0x600` | `0x600` | ✅ 一致 |
| `init_module` 重定位偏移 | `0x188` | `0x188` | `0x188` | ✅ 一致 |
| **`cleanup_module` 重定位偏移** | **`0x5a8`** | **`0x5b8`** | **`0x5b8`** | ❌ **不一致（0x10 差）** |
| `alt_cb_patch_nops` 的 `cpucap` | `0x8021`（cap 33） | `0x8001`（cap 1） | 混用 `0x8001`/`0x8021` | ✅ 设备侧存在 0x8021，非断裂 |
| `init_module` 首条指令 | `0xd503233f`（`paciasp`） | `0xd503233f` | `0xd503233f` | ✅ 一致（无 `bti c`，与 `CONFIG_ARM64_BTI_KERNEL` 未启用吻合） |
| 叶函数首指令（各取 5 个） | `paciasp` / 普通指令 | `paciasp` / 普通指令 | — | ✅ 一致 |
| `init_module` 前 4 字节 kCFI 类型哈希 | `0x36b1c5a6` | `0x36b1c5a6` | `0x36b1c5a6` | ✅ 一致 |

### 2.1 `struct module` 偏移差 0x10 的源码证据

`include/linux/module.h`（内核树 6.6.118）：

```
464:	int (*init)(void);
469:	struct mod_arch_specific arch;
516:	#ifdef CONFIG_DEBUG_INFO_BTF_MODULES
517:		unsigned int btf_data_size;
518:		void *btf_data;
...
569:	struct list_head source_list;
571:	struct list_head target_list;
574:	void (*exit)(void);
576:	atomic_t refcnt;
```

`btf_data_size`(4) + 对齐(4) + `btf_data`(8) = **0x10**，位于 `init` 之后、`exit` 之前 → `exit`/`cleanup_module` 偏移由 0x5a8 变为 0x5b8，与设备模块实测完全吻合。

---

## 第 3 节：根因裁决

### 3.1 主因（已实证）：`struct module` ABI 断裂

- **证据**：`cleanup_module` 重定位 0x5a8（探针） vs 0x5b8（pps_core/oplus_chg_v2）；内核树 `.config` 缺 `CONFIG_DEBUG_INFO_BTF_MODULES`；`module.h` 中该选项的 0x10 字节字段正位于 `exit` 之前。
- **为何没被加载器拦住**：`module_layout` 的 CRC 是我们从 `assets` 强制写入的 `0x4e276f37`，与设备一致 → `check_modstruct_version()` 通过，掩盖了真实布局差异。
- **后果**：内核按**它自己的偏移**读写 `mod->exit`（0x5b8）及其后的 `refcnt`、`source_list/target_list`、`kallsyms`、`core_kallsyms`、`sect_attrs`、`notes_attrs`、`percpu`、`percpu_size`、tracepoints/ftrace/kprobes/uprobes 计数、`arch` 之后的字段；这些字段在我们模块里落在别的成员上 → 轻则行为错乱（如 `exit` 读成 0 → `rmmod` 不执行 cleanup、kprobe 泄漏），重则解引用非法指针触发 oops。
- **是否就是 3 秒崩溃的直接触发点**：**待验证**（崩溃栈不可得）。但它是一处**必然存在、必须修复**的 ABI 缺陷——即使本次崩溃另有原因，带着它也不能进入下一轮真机加载。

### 3.2 次因（已实证，代码级，非崩溃直接证据）

- `oplus_cpa_protocol_get_power(x0, w1)` 的 `x0` 是 `struct oplus_mms *`（函数内 `bl oplus_mms_get_drvdata` 后再读 `[x0+0x32c]`），探针 `cpa_pre` 把它当 `struct oplus_cpa *`。`oplus_mms` 为 0x5a8 字节，读 `mms+0x32c..0x384` 不越界、不致命，但数据是错的。
- 另：`oplus_cpa_protocol_get_max_power` 同样以 `mms` 为 `x0`。

### 3.3 待验证项（需崩溃栈或最小化重测）

1. 探针 handler 对 `chip+0x7f0 → puc_strategy → soc_curves[0].temp_curves[0].rows` 的解引用（`rows` 若被误判为合法内核指针）；
2. `kname_eq()` 对 `client_strs[i]` 的间接读；
3. 模块以 `-fsanitize=array-bounds/local-bounds` 编译、设备 `CONFIG_UBSAN=y`，任一 UBSAN 触发即 `BUG()`（panic_on_warn 场景）；
4. `mon_pre` 的 `work - 0x190`（BTF+反汇编双证，但依赖偏移稳定）。

### 3.4 结论

**主因判定为 `struct module` ABI 断裂（已实证）**；崩溃的直接触发点仍需崩溃栈或最小化重测确认。**修复前不得再次加载本模块。**

---

## 第 4 节：`struct oplus_mms` 偏移与下一轮「最小化安全重编 + 单探针隔离」方案

### 4.1 `oplus_mms_get_drvdata` 与 `drv_data` 偏移

```
oplus_mms_get_drvdata:
0x18f324: ldr x0, [x0, #0x1e0]
0x18f328: ret
```

BTF：`struct oplus_mms` 大小 0x5a8，`+0x1e0` 为 `void *drv_data`（成员名在 vmlinux 字符串表，类型 `base:23`）。

**正确取 cpa 的路径**：kprobe 入口 `x0 = struct oplus_mms *` → 读 `*(u64 *)(x0 + 0x1e0)` → 得到 `struct oplus_cpa *`（需 `kaddr_valid` 校验）。

### 4.2 直接以 `struct oplus_cpa *` 为 `x0` 的函数（可作更干净的入口）

| 函数 | 地址 | 说明 |
| --- | --- | --- |
| `oplus_cpa_protocol_set_power(cpa, protocol, power)` | 0x5addc | `ldr w8,[x0,#0x32c]`，x0=cpa ✅ |
| `oplus_cpa_protocol_get_max_power_by_type(cpa, protocol)` | 0x5b914 | 直接读 `cpa+0x32c` ✅ |
| `oplus_cpa_protocol_set_max_power` / `restore_max_power` / `clear_power` 等 | 0x5ac24 起 | 均直接以 cpa 为 x0 |

（`oplus_cpa_protocol_get_power` 与 `oplus_cpa_protocol_get_max_power` 的 x0 是 mms，需先 `get_drvdata`。）

### 4.3 下一轮方案草案（待批准，本轮未执行）

1. **修构建配置（关键）**：用设备 `raw/config.txt` 作为基线（`O=<独立构建目录>`，不改内核树源码），启用 `CONFIG_DEBUG_INFO_BTF`/`CONFIG_DEBUG_INFO_BTF_MODULES`（或至少让 `struct module` 与设备一致）；重编后**先做离线断言**：`cleanup_module` 重定位 == `0x5b8`、`this_module` == `0x600`、kCFI 哈希 == `0x36b1c5a6`；**不要**再手工覆盖 `module_layout` CRC（让它由同源配置生成）。
2. **最小化探针**：只保留 `oplus_pps_curr_vote_callback` 一个 kprobe，只读 `votable` 的 `num_votes`/`client_strs`（`kname_eq` 用 `kptr_valid`）；去掉 `take_snap` 的 strategy 段、去掉 `mon_pre`、去掉 `cpa_pre`；先验证加载/卸载 5 轮不崩，再逐项加回（strategy → cpa → mon）。
3. **cpa 入口修正**：改用 `oplus_cpa_protocol_get_max_power_by_type`（x0=cpa）或 `mms+0x1e0` 取 drvdata。
4. **每次加载前**用本地脚本复核 `.ko` 的 `cleanup_module` 偏移与 `__versions`，任一不符即不加载。

**Phase 3-B 门禁**：本轮为离线 RCA，未进入 Phase 4，未改源码、未重编、未碰手机；等你审查后决定是否按 4.3 重编并重新申请真机加载。
