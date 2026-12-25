# Phase 4-B3 中低电量 `dry_run=0 patch_over_limits=1` 实测报告（55W 未达成，触发条件未命中）

- 结论：**本轮 55W 未解锁**。模块注册成功、CPA 补丁生效（2 条写入，`restored_ok=2/restored_fail=0`），但 **PPS 侧回调 `oplus_pps_curr_vote_callback` 全程 0 次命中（`seen_cb=0`）**，`patch_pps()` 从未执行 → `MAX_VOTER` 保持 **3000**、`effective=MAX_VOTER 3000`，充电被 3A 上限压住。
- 实测峰值：电池端 **−2853 mA @4.157 V ≈ 11.86 W**（21:50:53）；USB 端 PPS 电压 **8.365 V**（21:50:55 前），5 V 段峰值 1987 mA / 9.89 W。
- 可逆闭环正常：`writes=2 == bak_n=2`、`restored_ok=2`、`restored_fail=0`；`MAX_VOTER` 仍为 3000（未改过）；`dmesg` 0 异常；现场已清理。

---

## 第 1 节：`stat` 全字段解码（`raw/p4b3_stat_rw.txt`）

```
0 0 1 1 0 0 2 2
0 0 1 0 0 0
0 236
-1 0 0
0 0 0 0
0 0 0 0 0 0 0 0
0 0 0 0 0 0
0 -1 0 0 0 0
0 0 0 0
0:0/0/0 0:0/0/0 0:0/0/0 0:0/0/0 0:0/0/0 0:0/0/0
1 5
4/0/100000/100000 3/0/100000/100000 2/0/33000/33000 1/18000/18000/18000 5/18000/18000/18000
0 2176
```

| 行 | 字段 | 值 | 解码 |
| --- | --- | --- | --- |
| 1 | `dry_run force_bad patch_cpa patch_over aborted plan_writes writes bak_n` | `0 0 1 1 0 0 2 2` | `dry_run=0`、`patch_over_limits=1`、`aborted=0`；`plan_writes=0`（因 PPS 快照未发生，无拟改项）、**`writes=2`、`bak_n=2`**（仅 CPA 两条） |
| 2 | `pps vot cpa fp_ok fp_fail fp_bits` | `0 0 1 0 0 0` | **`pps_valid=0`、`vot_valid=0`**（回调未触发）、`cpa_valid=1` |
| 3 | `seen_cb seen_cpa` | `0 236` | **`seen_cb=0`**（关键）、`seen_cpa=236` |
| 4 | offsets | `-1 0 0` | 未定位（PPS 快照未发生） |
| 5–8 | config/limits/high/votable | 全 0 / `-1` | 同上 |
| 9 | puc | `0 0 0 0` | 未采样 |
| 10 | SOC 采样 | 全 `0:0/0/0` | 未采样 |
| 11–12 | cpa | `1 5` + 5 条 | 5 条表项；PPS 槽仍显示 **33000**（快照值），实际已被改写为 55000 |
| 13 | `chip_lo12 cpa_lo12` | `0 2176` | 仅低位 |

**2 条写入**：CPA `protocol==2` 的 `max_power_mw(+0x8)` 与 `max_power_dynamic(+0xc)` 由 33000 → 55000（`power_mw` 为 0 未动）。

---

## 第 2 节：第 2 次息屏插拔期间 `PPS_CURR` 各投票者实值

（`raw/p4b3_trace.txt`，21:50:26–21:50:55 段；`vot=` 原始字段）

| 投票者 | en | v | 说明 |
| --- | --- | --- | --- |
| **`MAX_VOTER`** | 1 | **3000** | **未被改写**（回调未命中） |
| **`BATT_TEMP_VOTER`** | 1 | **3000** | 常温 29.4 °C，读 `limits+0x70`（3A 3000） |
| **`STEP_VOTER`** | 1 | **3000** | PPS 段出现（en=1），值 3000 |
| `LED_ON_VOTER` | 0 | 0 | — |
| `PLC_VOTER` / `PARALLEL_VOTER` / `BAD_SUB_BTB_VOTER` / `IMP_VOTER` | 0 | 0 | — |
| `ADAPTER_MAX_POWER` | 0 | 0 | — |
| `COOL_DOWN_VOTER` | 1 | 15000 | 不限制 |
| `BATT_BAL_VOTER` | 0 | 0 | — |
| `SALE_MODE_VOTER` | 0 | 15000 | — |
| `IC_VOTER` | 1 | 13700 | 不限制 |
| `BATT_SOC_VOTER` | 0 | 0 | — |
| `LIMIT_FCL_VOTER` | 0 | 0 | — |
| `BASE_MAX_VOTER` | 1 | 5000 | 上限 |
| `HIDL_VOTER` | 0 | 0 | — |
| **`effective`** | — | **3000（`MAX_VOTER`, type=Min）** | 被 3000 封顶 |

---

## 第 3 节：峰值电压 / 电流 / 功率（43 个采样点）

| 指标 | 值 | 时刻 |
| --- | --- | --- |
| USB 电压峰值 | **8.365 V** | 21:50:55 |
| USB 电流峰值 | 1987 mA | 21:50:07 / 21:50:26（5 V 段） |
| USB 估算峰值功率（5 V 段） | 9.89 W | 21:50:07 |
| **电池端充电峰值** | **−2853 mA @4.157 V ≈ 11.86 W** | 21:50:53 |
| 电池温度 | 290–295（29.0–29.5 °C） | 全程 |
| 电量 | 25% → 26% | 全程 |

**对比**：上一轮 87% 电量时电池端峰值仅 −923 mA（≈4.09 W）；本轮 25% 电量、3A 上限下达到 −2853 mA（≈11.86 W），说明**中低电量确实避开了恒压段**，但 3A 上限（`MAX_VOTER=3000` 未被改写）仍是天花板。

---

## 第 4 节：`dmesg` 增量与还原闭环

```
module_lines 4
  [ 4651.664884] pps55w_rw: register cb_kp -> 0
  [ 4651.666421] pps55w_rw: register cpa_kp -> 0
  [ 4651.666423] pps55w_rw: mode dry_run=0 force_bad_fp=0 patch_cpa=1 patch_over=1
  [ 4787.451149] pps55w_rw: unloaded, restored_ok=2 restored_fail=0
window_lines 7800
kw Oops / BUG: / WARNING: / Call trace: / CFI failure / kCFI / KASAN / Unable to handle kernel   全部 0
avc 0
```

- **`restored_ok=2 == writes=2`、`restored_fail=0`** ✅（仅 CPA 两条写入，100% 还原）；
- 时间窗内 0 条异常/告警/CFI/kCFI/KASAN/avc；
- **无 `pps snapshot taken` 日志**，与 `seen_cb=0` 一致。

`PPS_CURR/status` 复核：`rmmod` 后 `MAX_VOTER en=1 v=3000`、`effective=MAX_VOTER type=Min v=3000`（`raw/p4b3_pps_restored.txt`），与加载前基线一致（本轮未改过 MAX_VOTER）。

---

## 第 5 节：清理与结论

| 项 | 结果 |
| --- | --- |
| `/data/local/tmp/` 下 `pps55w_rw_poc.ko`、`p4b3_sample.sh`、`p4b3_launch.sh`、`p4b3_trace.txt` | ✅ 全部删除（`ls` 无 `pps55w`/`p4b3` 条目） |
| `lsmod` 无 `pps55w_rw_poc` | ✅ |
| `/data/adb/service.d/` | ✅ 未改动（仅原有 2 个文件） |
| 未刷机 / 未重启 / 未碰业务仓库 | ✅ |
| 当前电量 / 温度 | 26% / 286（28.6 °C） |

**关键结论与下一步**：

1. 本轮 55W 未解锁的**直接原因不是门限值，而是触发点**：`oplus_pps_curr_vote_callback` 全程 0 次命中（`seen_cb=0`），`patch_pps()` 从未执行；`MAX_VOTER`/`limits+0x70`/`puc` 都没被改写。
2. 回调未命中的可能原因（待验证）：`vote()` 仅在**投票结果变化**时回调；本轮 `MAX_VOTER`/`STEP_VOTER`/`BATT_TEMP_VOTER` 全程恒为 3000，结果未变化 → 回调不触发。上一轮（87% 电量）`seen_cb=6` 是因为期间发生了 1000↔3000 的值变化。
3. **下一步建议**：增加一个与「结果变化」无关的触发点，例如：
   - 在 `cpa_pre`（`seen_cpa=236`，CPA 路径活跃）里通过 `cpa → ...` 拿到 `oplus_pps`（需查 BTF 路径）后触发 PPS 修补；或
   - 恢复 `oplus_pps_monitor_work` 探针（`mon_pre` 自带 `chip`，最直接），但需评估与 `cvchg.ko` 的探针冲突；
   - 或改用 kprobe on `oplus_pps_pdo_set`（`x0=chip`）。
4. 修复触发点后再测：预期 `MAX_VOTER` 3000→5000、`limits+0x70` 3000→5000、`puc` 行抬升 → `effective` 才能突破 3000。

**Phase 4-B3 门禁**：本轮到此停止，等你审查后再决定如何补触发点。
