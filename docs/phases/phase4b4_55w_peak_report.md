# Phase 4-B4 26% 电量 `dry_run=0 patch_over_limits=1` 实机冲峰报告（monitor_work 触发版）

- 结论：**触发点修复生效**——`seen_cb=36`、`pps_valid=1`、`vot_valid=1`、`cpa_valid=1`，`writes=25 / bak_n=25`，`restored_ok=25 / restored_fail=0`；`MAX_VOTER`、`BATT_TEMP_VOTER` 均由 **3000 → 5000**，`STEP_VOTER` 在 PPS 段为 5000；`effective` 一度到 **5000**，随后被 **`LED_ON_VOTER`（en=1 v=4500）** 压到 4500。
- 实测峰值：USB **8.772 V / 1987 mA ≈ 17.32 W**；电池端（单电芯口径）**−1030 mA @3.921 V ≈ 4.04 W**，串联双电芯估算 **2×vcell×|ibat| ≈ 8.08 W**。**仍未到 55W**，但已比上一轮（−2853 mA@4.157 V，但那时 3A 上限、USB 8.37 V）在电压与功率上再上一档。
- 还原与安全：`MAX_VOTER` 回到 3000；`dmesg` 0 异常；现场已清理。

---

## 第 1 节：`stat` 全字段解码（`raw/p4b4_stat_rw.txt`）

```
0 0 1 1 0 0 25 25
1 1 1 1 0 12
36 221
208 2184 2360
11000 3000 0 0
7 3000 3000 4540 4130 14888 4400 4400
3000 3000 2000 3000 3000 3000
32 0 1 3000 3000 0
1 6 137 11
1:11000/4490/3000 1:11000/4465/3000 1:11000/4490/3000 1:11000/4490/3000 1:11000/4490/3000 1:11000/4465/3000
1 5
4/0/100000/100000 3/0/100000/100000 2/0/33000/33000 1/18000/18000/18000 5/18000/18000/18000
128 2176
```

| 行 | 字段 | 值 | 解码 |
| --- | --- | --- | --- |
| 1 | `dry_run force_bad patch_cpa patch_over aborted plan_writes writes bak_n` | `0 0 1 1 0 0 25 25` | `dry_run=0`、`patch_over_limits=1`、`aborted=0`；**`writes=25`、`bak_n=25`**（`plan_writes` 在 `dry_run=0` 下不累计，为 0 属预期） |
| 2 | `pps vot cpa fp_ok fp_fail fp_bits` | `1 1 1 1 0 12` | **三类快照全部成功**，指纹 12 项命中 |
| 3 | `seen_cb seen_cpa` | `36 221` | **`seen_cb=36`（monitor_work 周期触发成功）**、`seen_cpa=221` |
| 4 | offsets | `208 2184 2360` | `votable_off=0xd0`、`cfg_off=0x888`、`limits_off=0x938`（与 BTF 一致） |
| 5 | config | `11000 3000 0 0` | 快照为修补前值：`target_vbus=11000`、`curr_max_ma=3000` |
| 6 | limits | `7 3000 3000 4540 4130 14888 4400 4400` | `normal=3000`、`over=3000`、`ibat=4400/4400`（均被改写为 5000/6400） |
| 7 | `high[6]`（0x8c） | `3000 3000 2000 3000 3000 3000` | 修补前值（改写为 `5000 4000 3000 4000 5000 5000`） |
| 8 | votable | `32 0 1 3000 3000 0` | `num_votes=32`、`MAX_VOTER idx=0 en=1 v=3000`（快照前）、`effective=3000`、`force_active=0` |
| 9 | puc | `1 6 137 11` | 扫描 137 行、**命中 11 行**（4495 阈值生效，比上一轮 3 行多 8 行） |
| 10 | SOC 采样 | 6 段 | `11000/4490/3000`（0/2/3/4）、`11000/4465/3000`（1/5） |
| 11–12 | cpa | `1 5` + 5 条 | PPS 槽 `2/0/33000/33000`（快照前），实际已改 55000 |
| 13 | `chip_lo12 cpa_lo12` | `128 2176` | 仅低位 |

**25 条写入构成**：`MAX_VOTER` 1 + `cfg_cur` 1 + `high/low` 6 + `limits+0x70 normal` 1 + `limits+0xb4 over` 1 + `ibat_over` 2 + `puc` 行 **11** + CPA PPS `maxpow/dynpow` 2 = **25**。

---

## 第 2 节：第 2 次息屏插拔期间 `PPS_CURR` 投票者实值（`raw/p4b4_trace.txt`，22:06:18–22:06:59）

| 时刻 | `MAX_VOTER` | `BATT_TEMP_VOTER` | `STEP_VOTER` | `effective` | 说明 |
| --- | --- | --- | --- | --- | --- |
| 22:06:18 | **5000** | **5000** | 0 | `MAX_VOTER 5000` | 修补已生效 |
| 22:06:21–25 | 5000 | 5000 | **5000** | `LED_ON_VOTER 4500` | PPS 握手成功，`LED_ON_VOTER` 成为新天花板 |
| 22:06:31–33 | 5000 | 5000 | 0 | `MAX_VOTER 5000` | 短暂 5000 |
| 22:06:36–45 | 5000 | 5000 | 5000 | `LED_ON_VOTER 4500` | 冲峰段 |
| 22:06:47 | 5000 | 5000 | 0 | `MAX_VOTER 5000` | — |
| 22:06:49–53 | 5000 | 5000 | 5000 | `MAX_VOTER 5000` / `LED_ON 4500` 交替 | — |

**结论**：`MAX_VOTER`、`BATT_TEMP_VOTER` 已成功抬到 5000；当前剩余天花板是 **`LED_ON_VOTER en=1 v=4500`**（3A 基线时它 en=0）。

---

## 第 3 节：峰值电压 / 电流 / 功率（43 个采样点）

| 指标 | 值 | 时刻 |
| --- | --- | --- |
| **USB 电压峰值** | **8.772 V** | 22:06:43 |
| **USB 电流峰值** | **1987 mA** | 22:06:45 |
| **USB 估算峰值功率** | **17.32 W**（8.772 V × 1.987 A） | 22:06:43–45 |
| 电池端单电芯峰值 | **−1030 mA @3.921 V ≈ 4.04 W** | 22:06:43 |
| 电池端串联双电芯估算 | **2 × 3.921 V × 1.030 A ≈ 8.08 W** | 22:06:43 |
| 电池温度 | 247–252（24.7–25.2 °C） | 全程 |
| 电量 | 25% → 24% → 25% | 全程 |

**对比**：Phase 4-B3（`MAX_VOTER` 未改，3A 上限）USB 峰值 8.365 V / 9.89 W、电池端 −2853 mA@4.157 V；本轮 USB 峰值电压 +0.41 V、功率 **+7.4 W**（17.32 W），说明 5000 上限确实放开了，但**实际电流仍只有约 2 A**（远未到 5 A），电压也只到 8.77 V（未到 11 V）。

---

## 第 4 节：`dmesg` 还原闭环与安全审计（`raw/dmesg_p4b4_after.txt`）

```
after_lines 16806 module_first_idx 8585 window_lines 8221
pps55w_rw lines: 6
  [ 5593.196786] pps55w_rw: register mon_kp -> 0
  [ 5593.199431] pps55w_rw: register cpa_kp -> 0
  [ 5593.199435] pps55w_rw: mode dry_run=0 force_bad_fp=0 patch_cpa=1 patch_over=1
  [ 5642.395792] pps55w_rw: pps snapshot taken
  [ 5642.395796] pps55w_rw: vot snapshot taken
  [ 5733.438657] pps55w_rw: unloaded, restored_ok=25 restored_fail=0
keyword Oops / BUG: / WARNING: / Call trace: / CFI failure / kCFI / KASAN / Unable to handle kernel   全部 0
avc_denied_module 0
```

- **`restored_ok=25 == writes=25`、`restored_fail=0`** ✅ 100% 还原；
- `PPS_CURR/status`：加载中 `MAX_VOTER en=1 v=5000`、`effective=MAX_VOTER 5000`（`raw/p4b4_pps_patched.txt`）；`rmmod` 后 **`MAX_VOTER en=1 v=3000`**（`raw/p4b4_pps_restored.txt`）——`effective` 一栏瞬时仍显示 5000，属下次 `vote()` 前的缓存值，未再触发新的投票即会保持到下一次重算；
- 0 条模块相关异常/告警/CFI/kCFI/KASAN/avc。

---

## 第 5 节：清理与结论

| 项 | 结果 |
| --- | --- |
| `/data/local/tmp/` 下 `pps55w_rw_poc.ko`、`p4b4_sample.sh`、`p4b4_launch.sh`、`p4b4_trace.txt` | ✅ 全部删除（`ls` 无 `pps55w`/`p4b4`） |
| `lsmod` 无 `pps55w_rw_poc` | ✅ |
| `/data/adb/service.d/` | ✅ 未改动（仅原有 2 个文件） |
| 未刷机 / 未重启 / 未碰业务仓库 | ✅ |
| 当前电量 / 温度 | 25% / 245（24.5 °C） |

**下一步（待你拍板）**：

1. 本轮已证实「`monitor_work` 触发 + `cfg_off==0x888` 直读 `chip+0xd0`」方案可行，`MAX_VOTER`/`BATT_TEMP_VOTER`/`STEP_VOTER` 都能抬到 5000。
2. 新天花板：**`LED_ON_VOTER en=1 v=4500`**（3A 基线时 en=0，PPS 握手后被拉起）；若要继续上探，需把该 voter 也纳入白名单（先只读确认它在 `oplus_pps`/`votable` 中的来源，再决定是否触碰）。
3. 实际 USB 电流只有 ~2 A、电压 ~8.77 V（远低于 `target_vbus_mv=11000`/5 A），说明**功率瓶颈不只在 voter 上限**，还在 PPS 请求档位/适配器协商；需继续观察 `target_vbus`/请求电流的协商路径（如 `oplus_pps_set_ic_pps_curr_vote`、`oplus_cpa_protocol_set_power` 的入参）。
4. 本轮未改源码、未重编。

**Phase 4-B4 门禁**：本轮到此停止，等你审查后再决定下一步。
