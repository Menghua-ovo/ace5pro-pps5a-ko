# Phase 4-B2-2 3A 基线下 `dry_run=0` 受控写入与 100% 还原验收报告

- 结论：**受控写入与可逆还原全部成功**——`dry_run=0` 加载后 `plan_writes=13`、`writes=13`、`bak_n=13`、`aborted=0`；`PPS_CURR: MAX_VOTER` 实测 **3000 → 5000**；`rmmod` 后 `restored_ok=13 restored_fail=0`，`MAX_VOTER` 回到 **3000**；`dmesg` 无 Oops/BUG/CFI/kCFI/KASAN/avc denied，设备未崩溃、未重启。
- 但**实际功率未达 55W**：`effective` 仍被 `BATT_TEMP_VOTER v=3000` 与 PPS 段 `STEP_VOTER v=1000` 限制，峰值 PPS 电压 8.86 V、电池充电电流峰值 −923 mA@4.43 V（≈4.1 W）。`MAX_VOTER` 解锁只是必要不充分条件（见第 5 节）。
- 现场已彻底清理，模块已卸载。

---

## 第 1 节：`stat` 全字段解码（`raw/p4b2_stat_3a_rw.txt`，`dry_run=0` 时读取）

```
0 0 1 0 0 0 13 13
1 1 1 1 0 12
6 165
208 2184 2360
11000 3000 0 0
7 3000 3000 4540 4130 14888 4400 4400
3000 3000 2000 3000 3000 3000
32 0 1 3000 1000 0
1 6 137 3
1:11000/4490/3000 1:11000/4465/3000 1:11000/4490/3000 1:11000/4490/3000 1:11000/4490/3000 1:11000/4465/3000
1 5
4/0/100000/100000 3/0/100000/100000 2/0/33000/33000 1/18000/18000/18000 5/18000/18000/18000
128 2176
```

| 行 | 字段 | 值 | 解码 |
| --- | --- | --- | --- |
| 1 | `dry_run force_bad patch_cpa patch_over aborted plan_writes writes bak_n` | `0 0 1 0 0 13 13 13` | **dry_run=0**；`aborted=0`；`plan_writes=13`、`writes=13`、`bak_n=13`（全部写入并备份） |
| 2 | `pps vot cpa fp_ok fp_fail fp_bits` | `1 1 1 1 0 12` | 三类快照成功，指纹 12 项命中 |
| 3 | `seen_cb seen_cpa` | `6 165` | 回调 6 次、CPA 入口 165 次 |
| 4 | offsets | `208 2184 2360` | 0xd0 / 0x888 / 0x938 |
| 5 | config | `11000 3000 0 0` | 快照为**修补前**值：`target_vbus=11000`、`curr_max_ma=3000`（3A） |
| 6 | limits | `7 3000 3000 4540 4130 14888 4400 4400` | `temp_num=7`、`normal=3000`、`over=3000`、`hw_vbat=4540`、`warm=4130`、`tmo=14888`、`ibat3=4400`、`ibatp=4400` |
| 7 | `high[6]`（0x8c 对齐） | `3000 3000 2000 3000 3000 3000` | high0..2 = 3000/3000/2000；low2..0 = 3000/3000/3000（修补前） |
| 8 | votable | `32 0 1 3000 1000 0` | `num_votes=32`、`MAX_VOTER idx=0 en=1 v=3000`、`effective=1000`、`force_active=0`（快照时点） |
| 9 | puc | `1 6 137 3` | `puc_ok=1 puc_n=6`，扫描 137 行、命中 3 行（拟改） |
| 10 | SOC 采样 | 6 段 | `11000/4490/3000`（段 0/2/3/4）、`11000/4465/3000`（段 1/5） |
| 11 | cpa | `1 5` | 5 条表项 |
| 12 | CPA 表 | 5 条 | `4/0/100000/100000`、`3/0/100000/100000`、**`2/0/33000/33000`（PPS）**、`1/18000/18000/18000`、`5/18000/18000/18000` |
| 13 | `chip_lo12 cpa_lo12` | `128 2176` | 仅低位掩码 |

**13 条写入的构成**：`MAX_VOTER` 3000→5000（1）+ `cfg_cur` 3000→5000（1）+ `high/low` 6 项（全部 `<` 目标 `[5000,4000,3000,4000,5000,5000]`）+ `puc` 行 3 行（`vbat≤4480` 且 `ibus==3000`）+ CPA PPS `max_power_mw`/`max_power_dynamic` 33000→55000（2）= **13**。

---

## 第 2 节：`MAX_VOTER` 变更与还原铁证

| 时点 | 文件 | `MAX_VOTER` | `effective` |
| --- | --- | --- | --- |
| 写入前（3A 基线） | `raw/p4b2_3a_pps_before.txt` | `en=1 v=3000` | `MAX_VOTER type=Min v=3000` |
| 写入后（模块加载中） | `raw/p4b2_pps_curr_patched.txt` | **`en=1 v=5000`** | `BATT_TEMP_VOTER type=Min v=3000` |
| `rmmod` 后 | `raw/p4b2_pps_curr_restored.txt` | **`en=1 v=3000`** | `BATT_TEMP_VOTER type=Min v=3000` |

- 写入后同表还可见：`LED_ON_VOTER en=1 v=4500`、`BATT_TEMP_VOTER en=1 v=3000`、`IC_VOTER en=1 v=13700`、`BASE_MAX_VOTER en=1 v=5000`；
- 还原后 `MAX_VOTER` 回到 3000，100% 可逆。

---

## 第 3 节：`dmesg` 还原与安全审计（`raw/dmesg_p4b2_after.txt`）

> 说明：本轮 `dmesg` 环形缓冲已滚动（基线文件为上一段启动的残留，`after` 为本 boot 全量），故按「第一条 `pps55w_rw` 起」的时间窗（11,353 行）统计。

```
pps55w_rw lines in window: 17
  [  103.225691] pps55w_rw: register cb_kp -> 0
  [  103.226774] pps55w_rw: register cpa_kp -> 0
  [  103.226775] pps55w_rw: mode dry_run=1 force_bad_fp=0 patch_cpa=1 patch_over=0
  [  138.600827] pps55w_rw: pps snapshot taken
  [  138.600829] pps55w_rw: vot snapshot taken
  [  212.611982] pps55w_rw: unloaded, restored_ok=0 restored_fail=0      ← dry_run=1 演练卸载
  [  212.817381] pps55w_rw: register cb_kp -> 0
  [  212.818910] pps55w_rw: register cpa_kp -> 0
  [  212.818911] pps55w_rw: mode dry_run=0 force_bad_fp=1 patch_cpa=1 patch_over=0
  [  225.761621] pps55w_rw: unloaded, restored_ok=0 restored_fail=0      ← force_bad_fp=1 负向卸载
  [  294.890708] pps55w_rw: register cb_kp -> 0
  [  294.892320] pps55w_rw: register cpa_kp -> 0
  [  294.892321] pps55w_rw: mode dry_run=0 force_bad_fp=0 patch_cpa=1 patch_over=0
  [  325.220447] pps55w_rw: pps snapshot taken
  [  325.220448] pps55w_rw: vot snapshot taken
  [  453.022078] pps55w_rw: unloaded, restored_ok=13 restored_fail=0     ← 正式写入卸载：13/13 还原
keyword Oops / BUG: / CFI failure / kCFI / KASAN / Unable to handle kernel   0
avc_denied_module 0
```

- **`restored_ok=13 == writes=13`、`restored_fail=0`** ✅ 100% 还原铁证。
- 时间窗内另有 1 条 `WARNING` 与 11 条 `Call trace`，逐条核对均为**与本模块无关的系统既有问题**：
  - `[31.751] WARNING mm/slub.c:2136 new_slab`（HeapTaskDaemon，发生在模块加载之前，基线文件中已有）；
  - `[121.827] oplus_bsp_dfr_hung_task_enhance`：`cpudmof` kthread 阻塞 >60s（系统既有）；
  - `[134.115] WARNING block/bdev.c:652 blkdev_flush_mapping`（`blkdev_put` 调用栈，与充电/探针无关；其 `Modules linked in` 只是列出已加载模块，栈中无 `pps55w_rw`）。
- 设备未崩溃、未重启（`/proc/last_boot_reason` 仍是 20:32:47 的**用户主动重启** `reboot,userrequested from pid 4134 (system_server)`）。

---

## 第 4 节：3A 基线 vs `dry_run=0` 实测对比（trace 39 点 / 43 点）

| 指标 | 3A 基线（`dry_run=1`） | `dry_run=0`（本次） |
| --- | --- | --- |
| 采样点 | 29 | 43 |
| USB 峰值电压 | 8.791 V | **8.860 V** |
| USB 峰值电流（5V 段） | 1987 mA | 1984 mA |
| USB 峰值功率（5V×电流） | 9.88 W | 9.86 W |
| PPS 段电池充电电流峰值 | −873 mA @4.401 V（≈3.84 W） | **−923 mA @4.427 V（≈4.09 W）** |
| PPS 段 `effective` | 1000（STEP_VOTER） | 1000（STEP_VOTER）/ 3000（BATT_TEMP_VOTER） |
| `MAX_VOTER` | 3000 | **5000**（已改） |

---

## 第 5 节：结论与遗留

1. **受控写入机制验证通过**：13 条写入全部落盘、全部有备份、`rmmod` 后 13/13 还原、`MAX_VOTER` 3000↔5000 双向可逆，零异常。
2. **55W 未解锁的原因**：`effective` 由 `BATT_TEMP_VOTER`（`v=3000`，电池温度/电量相关）与 PPS 段 `STEP_VOTER`（`v=1000`）压住，`MAX_VOTER=5000` 只是上限之一；要真正跑到 55W，下一阶段需评估是否受控触碰 `BATT_TEMP_VOTER`/`STEP_VOTER`（属更敏感门限，需另行授权与白名单设计）。
3. 现场已清理：`/data/local/tmp/` 下 5 个测试文件全部删除并核验（`ls` 无 `pps55w`/`p4b2` 条目）、`lsmod` 无残留、`/data/adb/service.d/` 未改动、`MAX_VOTER` 已回 3000。
4. 本轮未改源码、未重编；数据落盘：`raw/p4b2_stat_3a_rw.txt`、`raw/p4b2_pps_curr_patched.txt`、`raw/p4b2_pps_curr_restored.txt`、`raw/p4b2_rw_trace.txt`、`raw/dmesg_p4b2_after.txt`。

**Phase 4-B2-2 门禁**：本轮到此停止，等你审查后再决定是否进入下一阶段（55W 仍需处理 `BATT_TEMP_VOTER`/`STEP_VOTER`）。
