# Phase 4-A 受控可逆写入 PoC 编译与硬门禁审计（pps55w_rw_poc）

- 结论：**7 项硬门禁全部 PASS**，写入点审计 PASS（全文件仅 `patch_u32` 与 `rollback_all` 两处 `WRITE_ONCE`）。`dry_run` 默认 **1**（默认加载零写入），只有显式 `dry_run=0` 才执行受控写入；`force_bad_fp=1` 时指纹失败、`writes` 恒为 0。
- 产物：`poc_rw/pps55w_rw_poc.ko`，**243,664 字节**，SHA-256 `526b99505639fde64518e6e5035167dd92abece85ea9437067db1831f640d889`。
- 本轮 100% 离线：未执行 `adb`、未碰手机、未改 `<kernel-tree>/...` 原目录与两个业务仓库、未安装任何包。

---

## 第 1 节：模块参数（全部 0644）与安全默认值

| 参数 | 默认 | 语义 |
| --- | --- | --- |
| `dry_run` | **1** | 1 = 仅只读采样并统计 `plan_writes`，**绝不执行 WRITE_ONCE**；0 = 执行受控写入 |
| `force_bad_fp` | 0 | 1 = `cfg_off + 4` 模拟 OTA 漂移 → 指纹失败 → 不进入 patch（`writes == 0`） |
| `patch_cpa` | 1 | 1 = 修补 CPA PPS 功率 `33000 → 55000`（mW） |
| `patch_over_limits` | 0 | 0 = 不碰 over/ibat 门限；1 = 白名单 `3000→5000`、`4400→6400` |

---

## 第 2 节：7 项离线硬门禁原始输出（`scripts/verify_rw.py`）

```
== 7 项硬门禁 ==
1_this_module_0x600                      PASS
2_init_module_0x188                      PASS
3_cleanup_module_0x5b8                   PASS
4_kcfi_0x36b1c5a6                        PASS
5_note_property_0x02000000               PASS
6_guard_offset_1568                      PASS
7a_undef_within_whitelist                PASS
7b_versions_nonzero_and_match            PASS
7c_writes_only_in_patch_and_rollback     PASS
7d_dry_run_before_write                  PASS
7e_force_bad_fp_path                     PASS
7f_bak_256                               PASS
ALL_PASS: True
undef(8): __stack_chk_fail, _printk, alt_cb_patch_nops, memcpy, memset, param_ops_bool, register_kprobe, unregister_kprobe
versions(9): __stack_chk_fail=0xf0fdf6cb _printk=0x92997ed8 alt_cb_patch_nops=0xa65c6def memcpy=0x4829a47e
             memset=0xdcb764ad module_layout=0x4e276f37 param_ops_bool=0x327f4ed5 register_kprobe=0x0472cf3b
             unregister_kprobe=0xeb78b1ed
kcfi=0x36b1c5a6 guard=1568 note=['02000000']
WRITE_ONCE funcs: {'rollback_all': [206], 'patch_u32': [246]}
src_counts: {'WRITE_ONCE': 2, 'memset': 1, 'memcpy': 1, 'mutex': 0, 'kmalloc': 1(仅注释)}
```

| 项目 | 结果 |
| --- | --- |
| 产物 | `poc_rw/pps55w_rw_poc.ko`，243,664 字节 |
| SHA-256 | `526b99505639fde64518e6e5035167dd92abece85ea9437067db1831f640d889` |
| vermagic | `6.6.118-4k SMP preempt mod_unload modversions aarch64` |
| 未定义符号 | 8 个，全在白名单内（无 `mutex_lock/strncmp/kmalloc/workqueue/kallsyms_lookup_name`） |
| `__versions` | 9 条全非零、与 assets/abi.stg 逐比特一致 |
| kprobe 符号 | 仅 `oplus_pps_curr_vote_callback`、`oplus_cpa_protocol_get_power`（均带 `cb_reg`/`cpa_reg` 注销标志） |

---

## 第 3 节：写入点全量源码摘录与白名单核对

### 3.1 唯一写入入口 `patch_u32`（含 dry_run 先返回）

```c
static int patch_u32(u64 addr, u32 new_val)
{
	u32 cur;
	int i;

	if (!kptr_valid(addr) || (addr & 3ULL))
		return -EINVAL;
	cur = rd32(addr);
	if (cur == new_val)
		return 0;	/* 幂等：已是目标值 */
	if (dry_run) {
		g_plan_writes++;
		return 0;	/* 默认只读：绝不写 */
	}
	if (g_bak_n >= BAK_MAX)
		return -ENOSPC;
	for (i = 0; i < g_bak_n; i++) {
		if (g_bak[i].addr == addr)
			return 0;	/* 同一地址只备份一次，防覆盖原值 */
	}
	g_bak[g_bak_n].addr = addr;
	g_bak[g_bak_n].old = cur;
	g_bak[g_bak_n].expect = new_val;
	g_bak[g_bak_n].valid = 1;
	g_bak_n++;
	WRITE_ONCE(*(volatile u32 *)addr, new_val);
	smp_wmb();
	g_writes++;
	if (rd32(addr) != new_val)
		return -EIO;
	return 0;
}
```

### 3.2 还原路径 `rollback_all`（逆序）

```c
static void rollback_all(void)
{
	int i;

	g_restored_ok = 0;
	g_restored_fail = 0;
	for (i = g_bak_n - 1; i >= 0; i--) {
		if (!g_bak[i].valid)
			continue;
		WRITE_ONCE(*(volatile u32 *)g_bak[i].addr, g_bak[i].old);
		smp_wmb();
		if (rd32(g_bak[i].addr) == g_bak[i].old)
			g_restored_ok++;
		else
			g_restored_fail++;
		g_bak[i].valid = 0;
	}
	g_bak_n = 0;
}
```

`module_exit` 顺序：`unregister_kprobe(cpa)` → `unregister_kprobe(cb)` → `rollback_all()` → 打印 `restored_ok/restored_fail`。

### 3.3 受控修补清单与白名单核对表

| 项 | 目标/偏移 | 写前白名单 | 新值 | 触发条件 |
| --- | --- | --- | --- | --- |
| 1 | `MAX_VOTER`：`votable+0x020+idx*0x18+4` | `cur==3000`、`max_en==1`、`idx<32` | 5000 | `pps_valid && vot_valid` |
| 1b | `config.curr_max_ma`：`chip+cfg_off+8` | `cfg_cur==3000` | 5000 | 同上 |
| 2 | `limits+0x8c..0xa0`（high0..2 / low2..0，**6 项**） | `cur∈[1000..5000]` | `[5000,4000,3000,4000,5000,5000]` | 仅 `cur < target` 时抬升（不降） |
| 3 | `puc` 6×6 行 `rows+r*20+8` | `kaddr_valid`、`num∈[1..64]`、`vbus==11000`、`vbat∈[3800..4600]`、`ibus==3000` | `si≤3→5000`、`si==4→4000`、`si==5→不改` | 仅当分段上限 `>3000` |
| 4 | `limits+0x70` / `+0xb4` | `==3000` | 5000 | 仅 `patch_over_limits==1` |
| 4b | `limits+0xe0` / `+0xe4` | `==4400` | 6400 | 仅 `patch_over_limits==1` |
| 5 | CPA PPS 槽 `max_power_mw(+8)` / `max_power_dynamic(+0xc)` / `power_mw(+4)` | `==33000`（`power_mw==0` 不硬改） | 55000 | 仅 `patch_cpa==1`、`protocol==2` |

**永不触碰**：任何 `vbat` 截止电压、温区温度门限、`timeout`、`batt_low_temp0 (+0x88)`；所有写入均 `<= 5000`（电流）/`<= 6400`（ibat）/`<= 55000`（CPA mW）。

### 3.4 `dry_run` / `force_bad_fp` 的不可达性

- `dry_run==1`：`patch_u32` 在 `WRITE_ONCE` 之前 `return 0`（源码顺序已验证 `dry_run` 位于 `WRITE_ONCE` 之前，门禁 7d PASS）；
- `force_bad_fp==1`：`take_snap` 把 `cfg` 偏移 `+4` 后校验失败 `return -1` → `pps_valid` 保持 0 → `patch_pps` 不被调用（门禁 7e PASS），`writes` 恒为 0；
- 全文件仅 2 处 `WRITE_ONCE`（`patch_u32` 行 246、`rollback_all` 行 206）。

---

## 第 4 节：只读 `stat` 输出（0444，< 2048 字节）

行结构：`dry_run force_bad_fp patch_cpa patch_over_limits aborted plan_writes writes bak_n` → `pps_valid vot_valid cpa_valid fp_ok fp_fail fp_bits` → `seen_cb seen_cpa` → `offsets` → `config` → `limits` → `high[6]`（已按 `0x8c` 修正）→ `votable` → `puc ok n rows hit` + 6 个 SOC 段首行采样 → `cpa ok n` + 表项 `proto/pow/maxpow/dynpow` → `chip_lo12 cpa_lo12`。

**Phase 4-A 门禁**：7 项全绿、写入点审计通过，本轮到此停止；等你目审源码与 `.ko` 后再决定真机验证。
