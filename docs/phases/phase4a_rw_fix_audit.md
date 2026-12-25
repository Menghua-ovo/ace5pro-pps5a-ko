# Phase 4-A 快修审计（CPA 漏口封堵 / puc 电压边界与 3A 门控 / SOC 采样优化）

- 结论：3 处快修全部落地并重编，`scripts/verify_rw.py` **全部 7 项硬门禁 PASS**；`WRITE_ONCE` 仍仅存在于 `patch_u32`（L246）与 `rollback_all`（L206）两处。
- 新产物：`poc_rw/pps55w_rw_poc.ko`，**242,032 字节**，SHA-256 `195c042ee92720fabadbb7f2439841c2c763f53467a9f25f604cf33009907741`（替换上一版 243,664 字节 / `526b9950…`）。
- 100% 离线：未执行 `adb`、未碰手机、未改 `<kernel-tree>/...` 原目录与两个业务仓库、未安装任何包。

---

## 第 1 节：3 处快修

### 1.1 封死 `force_bad_fp` 与 `g_aborted` 的 CPA 漏口

```c
/* patch_pps() 入口（L466） */
if (force_bad_fp || g_aborted)
	return 0;

/* patch_cpa_power() 入口（L577） */
if (force_bad_fp || g_aborted || g_snap.fp_fail)
	return 0;
```

- 负向指纹测试（`force_bad_fp=1`）或任一路径异常回滚（`g_aborted=1`）后，`patch_pps` 与 `patch_cpa_power` 均直接返回 → **全模块 0 写入**；
- `patch_cpa_power` 额外检查 `g_snap.fp_fail`，即使 `cpa_pre` 先于 `cb_pre` 命中且 PPS 指纹随后失败，也不会补写 CPA。

### 1.2 收紧 `puc` 曲线电压边界 + 限定 3A 基线触发

```c
/* L530：仅 vbat <= 4480 的 3000mA 行才抬升（对齐 5A DTBO 实测 4470mV/5000mA 上限） */
if (seg > 3000U && vbus == 11000U &&
    vbat >= 3800U && vbat <= 4480U &&
    ibus == 3000U) { ... }

/* L468 / L487：仅 3A 基线才执行 limits 与 puc 抬升 */
is_3a = (g_snap.cfg_cur == 3000 || g_snap.max_val == 3000);
...
if (!is_3a)
	return 0;
```

- 高电压恒压降流尾段（`vbat > 4480`）的 `3000 mA` 行不再被误拉到 `5000 mA`；
- 在现有 5A DTBO（`cfg_cur=5000`、`MAX_VOTER=5000`）上加载时 `is_3a=0`，`MAX_VOTER`/`cfg_cur` 项也因 `!=3000` 跳过 → **`plan_writes == 0`、`writes == 0`（纯幂等）**。

### 1.3 `g_soc_sample` 采样逻辑

```c
/* take_snap()：每 SOC 段取所有合法槽位中首行 ibus 最大（vbus==11000）者 */
if (vbus == 11000U &&
    (!g_soc_ok[si] || (int)ibus > g_soc_sample[si][2])) {
	g_soc_ok[si] = 1;
	g_soc_sample[si][0] = (int)vbus;
	g_soc_sample[si][1] = (int)vbat;
	g_soc_sample[si][2] = (int)ibus;
}
```

- 不再固定采 `ti==0`（低温 1300 mA 槽），改为每 SOC 段取首行 `ibus` 最大且 `vbus==11000` 的槽位；
- `stat` 中 `puc ok n rows hit` 与 6 个 SOC 段采样保持不变，仅采样值更有代表性。

---

## 第 2 节：重编后 7 项硬门禁原始输出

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
```

| 项目 | 结果 |
| --- | --- |
| 产物 | `poc_rw/pps55w_rw_poc.ko`，242,032 字节 |
| SHA-256 | `195c042ee92720fabadbb7f2439841c2c763f53467a9f25f604cf33009907741` |
| vermagic | `6.6.118-4k SMP preempt mod_unload modversions aarch64` |
| 未定义符号 | 8 个，全在白名单内 |
| `__versions` | 9 条全非零、逐比特一致 |
| 写入点 | 仅 `patch_u32`（L246）、`rollback_all`（L206） |

---

## 第 3 节：门禁结论

3 处快修已全部落地，重编后 7 项硬门禁与写入点审计全部 PASS；本轮到此停止，等你目审后再决定真机验证。
