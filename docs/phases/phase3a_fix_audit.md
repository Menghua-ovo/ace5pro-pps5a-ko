# Phase 3-A 补修审计（扫描边界收紧 + monitor_work 偏移核验 + kprobe CRC 补齐）

- 结论：3 项补修全部完成，`.ko` 已重编并通过校验：**扫描窗口收紧到 `chip+0x800..0x980`**、`monitor_work` 偏移经 BTF+反汇编双证确认为 **0x190**、`__versions` **8/8 条全部非零**且与 `assets` 逐比特一致（`register_kprobe=0x0472cf3b`、`unregister_kprobe=0xeb78b1ed` 取自内核树 `android/abi_gki_aarch64.stg`）。
- 全程离线：未执行 `adb`、未碰手机、未修改内核树/两个仓库（仅只读解析 `abi.stg`）、未安装任何软件。

---

## 第 1 节：`abi.stg` 11 符号提取、9/9 交叉验真与重编后 `__versions`

### 1.1 文件定位

| 路径 | 结果 |
| --- | --- |
| `gki/aarch64/abi.stg` | 不存在 |
| `android/abi_gki_aarch64.stg` | **存在**，7,866,854 字节，9,197 个 `elf_symbol` 块 |
| `CONFIG_MODULE_FORCE_LOAD`（`.config`） | `# CONFIG_MODULE_FORCE_LOAD is not set`（仅作记录，本方案不依赖强制加载） |

解析方式：本地 Python 正则提取 `elf_symbol { ... }` 块，取 `name`、`is_defined`、`type`、`binding`、`crc`（`scripts/parse_abi_stg.py`）。

### 1.2 11 符号提取与验真（`is_defined: true`）

| 符号 | `abi.stg` CRC | defined | 类型 | 与 assets 比对 |
| --- | --- | --- | --- | --- |
| `__stack_chk_fail` | `0xf0fdf6cb` | true | FUNCTION | ✅ 一致 |
| `_printk` | `0x92997ed8` | true | FUNCTION | ✅ 一致 |
| `alt_cb_patch_nops` | `0xa65c6def` | true | FUNCTION | ✅ 一致 |
| `kstrtoint` | `0x8c8569cb` | true | FUNCTION | ✅ 一致 |
| `memcpy` | `0x4829a47e` | true | FUNCTION (WEAK) | ✅ 一致 |
| `memset` | `0xdcb764ad` | true | FUNCTION (WEAK) | ✅ 一致 |
| `module_layout` | `0x4e276f37` | true | FUNCTION | ✅ 一致 |
| `param_ops_bool` | `0x327f4ed5` | true | OBJECT | ✅ 一致 |
| `param_ops_int` | `0xa8d76d3d` | true | OBJECT | ✅ 一致 |
| `register_kprobe` | **`0x0472cf3b`** | true | FUNCTION | n/a（assets 未引用） |
| `unregister_kprobe` | **`0xeb78b1ed`** | true | FUNCTION | n/a（assets 未引用） |

**9/9 全部逐比特一致** → 该 `abi.stg` 与本机 GKI 6.6 同源，因此 `register_kprobe`/`unregister_kprobe` 的 CRC 可信。

### 1.3 写入 symvers 并重编

`poc_ro/gki66_11sym.symvers` 已更新为：

```
0x0472cf3b	register_kprobe	vmlinux	EXPORT_SYMBOL_GPL
0xeb78b1ed	unregister_kprobe	vmlinux	EXPORT_SYMBOL_GPL
```

重编后 `pps55w_ro_probe.ko`（224,360 字节）校验输出：

```
vermagic=6.6.118-4k SMP preempt mod_unload modversions aarch64
this_module size = 0x600
__stack_chk_fail       crc=0xf0fdf6cb
_printk                crc=0x92997ed8
alt_cb_patch_nops      crc=0xa65c6def
memcpy                 crc=0x4829a47e
module_layout          crc=0x4e276f37
param_ops_bool         crc=0x327f4ed5
register_kprobe        crc=0x0472cf3b
unregister_kprobe      crc=0xeb78b1ed
total versions 8
undefined syms: 7
   __stack_chk_fail / _printk / alt_cb_patch_nops / memcpy / param_ops_bool / register_kprobe / unregister_kprobe
```

**`__versions` 8/8 条全部非零且与 assets/abi.stg 逐比特吻合；未定义符号 7 个，全部落在 11 符号白名单内（白名单外 0、禁用符号 0）；`this_module == 0x600`。**

---

## 第 2 节：`struct oplus_pps` 中 `monitor_work` 偏移的 BTF 原始证据

### 2.1 BTF 输出（`scripts/btf_monitor_off.py`，split-BTF base_type_id=141765 / base_str_off=2495350）

```
struct oplus_pps size=0xcb0 vlen=157
  +0x100  name=wired_icl_votable        type_id=141820 type=struct votable *
  +0x108  name=switch_check_work        type_id=817    type=<base:817>
  +0x190  name=<base_str:193078>        type_id=817    type=<base:817>
  +0x218  name=imp_uint_init_work       type_id=817    type=<base:817>
```

- `+0x190` 与 `+0x108 switch_check_work`、`+0x218 imp_uint_init_work` 同为 **type_id=817**（vmlinux BTF 的 `struct delayed_work`），成员名在 vmlinux 字符串表（`<base_str:193078>`），模块 BTF 无法解析名字，但偏移与类型可确认。
- `struct delayed_work` = `{ struct work_struct work; struct timer_list timer; ... }`，`work.func` 在 `work_struct` 内偏移 `+0x18` → 该成员内 `func` 在 `chip+0x190+0x18 = chip+0x1a8`。

### 2.2 反汇编双证

**证据 A（probe 中把 `oplus_pps_monitor_work` 函数指针写入 `chip+0x1a8`）**

```
0x0ad0c8: str  x8, [x19, #0x1a0]
0x0ad0cc: adrp x8, 0xad000            ; 取 oplus_pps_monitor_work 地址（.text 节符号 + addend）
0x0ad0d0: add  x8, x8, #0x0
0x0ad0dc: str  x8, [x19, #0x1a8]      ; work.func = oplus_pps_monitor_work
0x0ad0e0: bl   init_timer_key
```

（`x19` 为 probe 中的 chip 基址；`0x1a8 = 0x190 + 0x18`）

**证据 B（`oplus_pps_monitor_work` 入口反推 chip）**

```
0x0af30c: sub  x24, x0, #0x140        ; x24 = chip + 0x50（BTF: +0x050 gauge_topic）
0x0af310: mov  x19, x0
0x0af318: sub  x20, x0, #0x190        ; x20 = chip
0x0af320: ldr  x8, [x24, #0x0]        ; 读 chip->gauge_topic
```

**结论**：`monitor_work` 偏移确认为 **0x190**，`CHIP_MON_WORK_OFF` 保持不变，`mon_probe` 默认值仍为 1（可用 `insmod mon_probe=0` 关闭）。

---

## 第 3 节：更新后源码的 0 写指令审计与核心代码

### 3.1 扫描边界收紧（`pps55w_ro_probe.c` 第 42–48 行）

```c
#define CHIP_ANCHOR_LO		0x000U	/* votable 指针搜索窗口 */
#define CHIP_ANCHOR_HI		0x200U
#define CHIP_CFG_LO		0x800U	/* config 扫描窗口（当前 0x888），收紧到 0x980 */
#define CHIP_CFG_HI		0x980U	/* 最远读 chip+0x97c+8+4 = 0x988，严格 < CHIP_SIZE */
#define CHIP_SIZE		0xcb0U	/* sizeof(struct oplus_pps)（Phase 1 split-BTF） */
#define CFG_TO_LIMITS		0xb0U	/* limits = cfg + 0xb0（当前 0x938） */
```

越界核对（全部相对 `chip`）：

| 访问 | 最远地址 | 上限 0xcb0 |
| --- | --- | --- |
| anchor 扫描 `chip+0x000..0x1f8`（rd64） | 0x1f8+8 = 0x200 | ✅ |
| config 扫描 `chip+0x800..0x97c`（rd32 + rd32(+8)） | 0x97c+8+4 = 0x988 | ✅ |
| `lim = cfg+0xb0`，`lim+0xe8` 校验 | 0xa2c+0xe8 = 0xb14 | ✅ |
| limits 字段读（+0xe4 最大） | 0xa2c+0xe4+4 = 0xb14 | ✅ |
| `chip+0x7f0` 读 strategy 指针（rd64） | 0x7f8 | ✅ |
| `monitor_work`：`work-0x190` → chip，再走同一套扫描 | 同上 | ✅ |

### 3.2 0 写指令审计（`raw/fix_src_audit.txt`）

| 检查项 | 命中 |
| --- | --- |
| `WRITE_ONCE` / `atomic_set(`（非 release） | 0 / 0 |
| `copy_to_user` / `copy_from_user` / `probe_kernel_write` | 0 |
| `strcpy` / `strncpy` / `memmove` | 0 |
| `memset(` | 1（`memset(&s, 0, sizeof(s))`，本地栈） |
| `memcpy(` | 1（`memcpy(&s, &g_snap, sizeof(s))`，源为本模块静态、目的为本地栈） |
| 写目标指针 `*(...)=` | **0** |
| 目标字段赋值 `chip->x =` / `cpa->x =` / `votable->x =` | **0** |

### 3.3 核心代码原文（便于进真机前目审）

**`kaddr_valid`**

```c
static inline int kaddr_valid(u64 p)
{
	if (p < KERN_VA_MIN)
		return 0;
	if (p & 7ULL)
		return 0;
	return 1;
}
```

**`kname_eq`**

```c
static int kname_eq(u64 kptr, const char *lit, int max)
{
	int i;

	if (!kaddr_valid(kptr))
		return 0;
	for (i = 0; i < max; i++) {
		char c = (char)READ_ONCE(*(volatile char *)(kptr + (u64)i));

		if (c != lit[i])
			return 0;
		if (c == '\0')
			return 1;
	}
	return 0;
}
```

**`capture_pps`（含 cfg/limits 强指纹；只读）**

```c
static int capture_pps(u64 chip, u64 votable)
{
	unsigned long flags;
	int r = 0;

	if (READ_ONCE(g_snap.valid))
		return 0;
	if (!snap_lock(&flags))
		return 0;
	if (!g_snap.valid) {
		r = take_snap(chip, votable);
		if (r < 0) {
			if (!g_snap.fp_fail) {
				g_snap.fp_fail = 1;
				r = -1;
			} else {
				r = 0;
			}
		}
	}
	snap_unlock(flags);
	return r;
}
```

**`capture_cpa`**

```c
static void capture_cpa(u64 cpa)
{
	unsigned long flags;

	if (!kaddr_valid(cpa))
		return;
	if (snap_lock(&flags)) {
		if (!g_cpa)
			g_cpa = cpa;
		snap_unlock(flags);
	}
}
```

**`stat_get`（读取快照并格式化；取锁后 `memcpy` 到本地栈，锁外格式化）**

```c
static int stat_get(char *buf, const struct kernel_param *kp)
{
	struct ro_snap s;
	unsigned long flags;
	int n = 0, i;

	(void)kp;
	memset(&s, 0, sizeof(s));
	s.max_idx = -1;
	if (snap_lock(&flags)) {
		memcpy(&s, &g_snap, sizeof(s));
		snap_unlock(flags);
	}
	s.seen_cb = atomic_read(&g_seen_cb);
	s.seen_pdo = atomic_read(&g_seen_pdo);
	s.seen_mon = atomic_read(&g_seen_mon);
	s.seen_cpa = atomic_read(&g_seen_cpa);

	/* 15 行：valid/fp | seen | offsets | config | limits | high[6] | votable |
	 *        strategy | cpa | chip_lo12/cpa_lo12 */
	...
	return n;
}
```

**`pps55w_ro_init` / `pps55w_ro_exit`**

```c
static int __init pps55w_ro_init(void)
{
	int ret;

	ret = register_kprobe(&cb_kp);
	pr_info("pps55w_ro: register cb_kp -> %d\n", ret);
	if (ret)
		return ret;
	ret = register_kprobe(&pdo_kp);
	pr_info("pps55w_ro: register pdo_kp -> %d\n", ret);
	ret = register_kprobe(&mon_kp);
	pr_info("pps55w_ro: register mon_kp -> %d\n", ret);
	ret = register_kprobe(&cpa_kp);
	pr_info("pps55w_ro: register cpa_kp -> %d\n", ret);
	return 0;
}

static void __exit pps55w_ro_exit(void)
{
	unregister_kprobe(&cpa_kp);
	unregister_kprobe(&mon_kp);
	unregister_kprobe(&pdo_kp);
	unregister_kprobe(&cb_kp);
	pr_info("pps55w_ro: unloaded\n");
}
```

> 说明：`capture_pps` 调用的 `take_snap()` 为只读快照主体（锚点/指纹/字段读取），全部使用 `READ_ONCE`；`stat_get` 的 `memset/memcpy` 目的均为本地栈 `struct ro_snap s`。

---

## 第 4 节：本轮交付物

| 文件 | 说明 |
| --- | --- |
| `poc_ro/pps55w_ro_probe.c` | 631 行，扫描窗口 0x800..0x980，`CHIP_SIZE=0xcb0` 边界校验 |
| `poc_ro/gki66_11sym.symvers` | 11 符号 CRC（含 `0x0472cf3b` / `0xeb78b1ed`） |
| `poc_ro/pps55w_ro_probe.ko` | 229,680 字节，`__versions` 9/9 非零，`this_module=0x600`（见第 5 节快修后重编） |
| `phase3a_fix_audit.md` | 本文件 |

**Phase 3-A 补修门禁**：本轮到此停止，未进入 Phase 3-B（未插手机、未加载模块），等人工审查放行。

---

## 第 5 节：真机前逻辑/安全快修（3 项）与重编校验

### 5.1 指针校验拆分（拦截 ERR_PTR）

```c
/* 指针值域校验（不要求对齐）：用于读 .rodata 字符串（如 "MAX_VOTER"） */
static inline int kptr_valid(u64 p)
{
	if (p < KERN_VA_MIN)
		return 0;
	if (p >= (u64)-4096LL)	/* 拦截 ERR_PTR / -errno 区间 */
		return 0;
	return 1;
}

/* 结构体/指针成员读取：必须 8 字节对齐 */
static inline int kaddr_valid(u64 p)
{
	return kptr_valid(p) && !(p & 7ULL);
}
```

`kname_eq()` 改用 `kptr_valid()`（不再要求对齐），修复 `.rodata.str1.1` 中 `"MAX_VOTER"` 因非 8 字节对齐被误杀的问题；结构体/指针成员读取仍走 `kaddr_valid()`。

### 5.2 第一重锚点 / `g_chip` / 三路独立采样

- `take_snap()` 改为局部 `int vot_off = -1;` 搜索 `chip+0x00..0x200`；未命中立即 `return -1`，**命中后才写** `g_snap.votable_off = vot_off;`；成功路径写 `g_chip = chip;`。
- `g_snap` 的单一 `valid` 拆为 `pps_valid` / `vot_valid` / `cpa_valid`；`init` 中显式 `g_snap.votable_off = -1; g_snap.max_idx = -1;`。
- `pdo_pre` / `mon_pre` 只补采 `pps_valid`；`cb_pre` 先 `capture_pps()`，再**无条件**调用 `capture_vot()`——即使 `pps_valid==1`，只要 `!vot_valid` 仍执行一次锚点与 votable 只读采样（`take_vot_fields()`：`num_votes` / `MAX_VOTER` / `eff` / `force_active`）。
- `capture_cpa()` 在 `!cpa_valid` 时持锁直接 `take_cpa_fields()` 填充 `cpa_proto/pow/maxpow` 并置 `cpa_valid=1`，不再依赖 `take_snap()` 调用顺序。
- `stat` 第一行改为 `pps_valid vot_valid cpa_valid fp_ok fp_fail fp_bits`。

### 5.3 kprobe 注册标志与 `puc_strategy_temp_curves` BTF 复核

- 新增 `cb_reg / pdo_reg / mon_reg / cpa_reg`，`pps55w_ro_exit()` 仅注销注册返回 0 的探针。
- BTF 复核（`scripts/btf_dump.py puc_strategy_temp_curves`）：

```
struct puc_strategy_temp_curves (size=0x10 / 16 bytes)
  +0x000  <base_str:325>     struct puc_strategy_data *     ; rows 指针
  +0x008  <base_str:49510>   <base:13>                      ; num (int)
```

与代码 `rows = rd64(tc); num = rd32(tc + 8U);` 完全一致，无需修改。

### 5.4 重编与最终门禁

| 项目 | 结果 |
| --- | --- |
| 源码 | `poc_ro/pps55w_ro_probe.c`，712 行 |
| `gcc -fsyntax-only` | `SYNTAX_OK` |
| `.ko` | 229,680 字节 |
| SHA-256 | `7e0f6494261118a24054c4b07e9ff0741047eb484cbbd9206308fba80cbe36c6` |
| `this_module` | **0x600** |
| `__versions` | **9/9 非零**（新增 `memset=0xdcb764ad`，仍在 11 符号白名单内） |
| 未定义符号 | **8 个**：`__stack_chk_fail`、`_printk`、`alt_cb_patch_nops`、`memcpy`、`memset`、`param_ops_bool`、`register_kprobe`、`unregister_kprobe`，白名单外 0、禁用符号 0 |
| 0 写审计 | `WRITE_ONCE`/`copy_to_user`/目标指针赋值/目标字段赋值 全部 0；`memset`/`memcpy` 各 1 处（本地栈） |

> 说明：`__versions` 由 8 条变为 9 条是因为代码改动后编译器引入了 `memset` 调用（结构体变大），属白名单内符号，不影响门禁。

**结论**：3 项快修完成，`.ko` 重编并通过全部校验；未进入 Phase 3-B，等人工审查放行。
