# Phase 4-B5 120 秒长窗息屏冲峰报告（PPS 起流成功，电池端 38.27 W / 适配器请求 9740 mV×5000 mA）

- **结论**：本轮 PPS **成功起流**——`set_pps_config` 最高 **9740 mV / 5000 mA**，`ibat now` 最负 **−4313 mA**，同采样点电池端（串联双电芯）**2 × 4.452 V × 4.298 A = 38.27 W**；较 Phase 4-B4（17.32 W，且当时是 PD Buck）大幅提升。
- 但仍**未到 55 W**：`effective` 被新出现的 **`LIMIT_FCL_VOTER`（4250 mA）** 封顶，且适配器电压只到 9740 mV（非 11 V）。
- 还原闭环：`writes=25 / bak_n=25`、`restored_ok=25 / restored_fail=0`；`MAX_VOTER` 已回 **3000**；`dmesg` 0 异常；现场已清理。

---

## 第 1 节：`stat` 全字段解码（`raw/p4b5_stat_rw.txt`）

```
0 0 1 1 0 0 25 25
1 1 1 1 0 12
130 330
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
| 1 | `dry_run force_bad patch_cpa patch_over aborted plan_writes writes bak_n` | `0 0 1 1 0 0 25 25` | `dry_run=0`、`patch_over_limits=1`、`aborted=0`、**`writes=25`、`bak_n=25`** |
| 2 | `pps vot cpa fp_ok fp_fail fp_bits` | `1 1 1 1 0 12` | 三类快照成功，指纹 12 项 |
| 3 | `seen_cb seen_cpa` | `130 330` | monitor_work 命中 130 次、CPA 330 次 |
| 4 | offsets | `208 2184 2360` | `0xd0 / 0x888 / 0x938` |
| 5 | config | `11000 3000 0 0` | 快照为修补前值 |
| 6 | limits | `7 3000 3000 4540 4130 14888 4400 4400` | 修补前值 |
| 7 | `high[6]` | `3000 3000 2000 3000 3000 3000` | 修补前值 |
| 8 | votable | `32 0 1 3000 3000 0` | 快照前 `MAX_VOTER=3000` |
| 9 | puc | `1 6 137 11` | 137 行扫描、11 行命中 |
| 10 | SOC 采样 | 6 段 | `11000/4490/3000`（0/2/3/4）、`11000/4465/3000`（1/5） |
| 11–12 | cpa | `1 5` + 5 条 | PPS 槽 `2/0/33000/33000`（修补前） |
| 13 | `chip_lo12 cpa_lo12` | `128 2176` | 低位 |

**25 条写入**：`MAX_VOTER` 1 + `cfg_cur` 1 + `high/low` 6 + `limits+0x70` 1 + `limits+0xb4` 1 + `ibat_over` 2 + `puc` 行 11 + CPA 2 = 25。

---

## 第 2 节：`PPS_CURR` 投票者实值

| 时点 | 文件 | `MAX_VOTER` | `effective` |
| --- | --- | --- | --- |
| 加载前（3A 基线） | `raw/p4b5_pps_before.txt` | `en=1 v=3000` | `MAX_VOTER 5000`（上一轮残留缓存） |
| 修补后 | `raw/p4b5_pps_patched.txt` | **`en=1 v=5000`** | **`LIMIT_FCL_VOTER type=Min v=4250`** |
| `rmmod` 后 | `raw/p4b5_pps_restored.txt` | **`en=1 v=3000`** | `LIMIT_FCL_VOTER 4250` |

- 本轮 `MAX_VOTER`、`BATT_TEMP_VOTER`、`STEP_VOTER` 均到 5000（trace 中可见）；
- **新天花板：`LIMIT_FCL_VOTER = 4250`**（该 voter 在本轮 PPS 起流后才出现，B4 时未见）。

---

## 第 3 节：峰值（同一采样点计算，`raw/p4b5_trace.txt` 58 点）

| 指标 | 值 | 时刻 | 说明 |
| --- | --- | --- | --- |
| **USB 峰值（同点 uv×ui）** | **8.74 W** | 22:27:02 | uv=5.022 V、ui=1741 mA（5 V 段，非 PPS） |
| **电池端峰值（同点 2×bv×\|bi\|）** | **38.27 W** | 22:27:52 | bv=4.452 V、bi=**−4298 mA**（PPS 段） |
| 最高 USB 电压（trace） | **9.005 V** | 22:28:15 | 当时 ui 仅 3 mA（PPS 段 sysfs 电流不反映真实值） |
| 最负电池电流（trace） | **−4298 mA** | 22:27:52 | — |
| `dmesg` 最高 `set_pps_config` 电压 | **9740 mV** | 6932.51 s | 后段 9740 mV 稳定 |
| `dmesg` 最高 `set_pps_config` 电流 | **5000 mA** | 6899.41 s | — |
| `dmesg` 最负 `ibat now` | **−4313 mA** | 6933.91 s | 与 trace −4298 mA 吻合 |

**说明**：PPS 段 `usb/current_now`（`ui`）在 sysfs 只读出 0–12 mA（本机该节点不反映 PPS 输入电流），因此 **USB 端功率在 PPS 段无法用 `uv*ui` 计算**；适配器侧请求值取 dmesg：**9740 mV × 5000 mA ≈ 48.7 W**。电池端按同采样点 `2 × 4.452 V × 4.298 A = 38.27 W`。

**对比**：Phase 4-B4 电池端峰值 17.32 W（PD Buck，PPS 未起流）→ 本轮 **38.27 W**（PPS 起流，+21 W）。

---

## 第 4 节：`dmesg` 还原闭环与安全审计（`raw/dmesg_p4b5_after.txt`）

```
after_lines 15376 module_first_idx 6643 window_lines 8733
pps55w_rw lines: 6
  [ 6839.070165] pps55w_rw: register mon_kp -> 0
  [ 6839.072008] pps55w_rw: register cpa_kp -> 0
  [ 6839.072010] pps55w_rw: mode dry_run=0 force_bad_fp=0 patch_cpa=1 patch_over=1
  [ 6886.747227] pps55w_rw: pps snapshot taken
  [ 6886.747230] pps55w_rw: vot snapshot taken
  [ 7005.659673] pps55w_rw: unloaded, restored_ok=25 restored_fail=0
keyword Oops / BUG: / WARNING: / Call trace: / CFI failure / kCFI / KASAN / Unable to handle kernel   全部 0
avc_denied_module 0
```

- **`restored_ok=25 == writes=25`、`restored_fail=0`** ✅ 100% 还原；
- `MAX_VOTER` 已回 **3000**（`raw/p4b5_pps_restored.txt`）；
- 0 条模块相关异常/告警/CFI/kCFI/KASAN/avc。

---

## 第 5 节：清理与结论

| 项 | 结果 |
| --- | --- |
| `/data/local/tmp/` 下 `pps55w_rw_poc.ko`、`p4b5_sample.sh`、`p4b5_launch.sh`、`p4b5_trace.txt` | ✅ 全部删除（`ls` 无 `pps55w`/`p4b5`） |
| `lsmod` 无 `pps55w_rw_poc` | ✅ |
| `/data/adb/service.d/` | ✅ 未改动（仅原有 2 个文件） |
| 未刷机 / 未重启 / 未碰业务仓库 | ✅ |
| 当前电量 / 温度 | 27% / 229（22.9 °C） |

**结论与下一步**：

1. **长窗息屏策略生效**：PPS 起流成功，电池端 38.27 W、适配器请求 9740 mV×5000 mA（≈48.7 W），`ibat` 从 B4 的 +0.3 A（净放电）变为 **−4.3 A（充入）**。
2. **仍未到 55 W**：`effective` 被 **`LIMIT_FCL_VOTER 4250`** 封顶；适配器电压 9740 mV（未到 11 V）；两者是继续上探的直接抓手。
3. 若下一步继续：需离线核查 `LIMIT_FCL_VOTER` 的来源（`oplus_pps`/`votable` 哪个模块投票）与 11 V 档位的协商上限；本轮未改源码、未重编。

**Phase 4-B5 门禁**：本轮到此停止，等你审查后再决定下一步。
