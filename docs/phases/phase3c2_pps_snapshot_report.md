# Phase 3-C-2 PPS 充电态完整只读快照报告（offsets / config / limits / votable / puc / cpa）

- 结论：**正向探针在 PPS 充电态一次性采齐快照，0 内核异常**。`pps_valid=1 vot_valid=1 fp_ok=1 fp_bits=11`、`seen_cb=4`、`votable_off=208 (0xd0)`、`cfg_off=2184 (0x888)`、`limits_off=2360 (0x938)`；`MAX_VOTER` 槽位 `idx=0 / en=1 / val=5000`，`effective_result=4500`；`puc` 6 个温区槽位中 5 个有效；**`cpa_valid=0`（`seen_cpa=123`，指纹未通过）**——见第 3 节。
- `.ko`：`poc_ro_full/pps55w_ro_full.ko`，221,896 字节，SHA-256 `c69e34491add093b293aefb8e2d2a40e44722484eb155d8c4c6451e500293030`（本地/机端一致）。
- 现场已清理：模块已卸载、`/data/local/tmp/pps55w_ro_full.ko` 已删除、`/data/adb/service.d/` 未改动、未刷机、未重启。

---

## 第 1 节：`stat` 原始输出

`raw/p3c2_stat_pps_normal.txt`（PPS 充电态，`read_puc=1 hook_cpa=1 force_bad_fp=0`）：

```
1 1 0 1 0 11
4 123
208 2184 2360
11000 5000 0 0
7 5000 5000 4540 4130 14888 6400 6400
400 5000 4000 3000 4000 5000
32 0 1 5000 4500 0
1 6 2:11000/4140/1300 5:11000/4150/2100 7:11000/4150/2700 5:11000/4470/5000 0:0/0/0 5:11000/4470/5000
0 0 
128 0
```

---

## 第 2 节：逐字段解码

| 行 | 字段 | 原始值 | 解码 |
| --- | --- | --- | --- |
| 1 | `pps_valid vot_valid cpa_valid fp_ok fp_fail fp_bits` | `1 1 0 1 0 11` | PPS/votable 快照成功；CPA 未通过；指纹命中 11 项（≥4 门限通过） |
| 2 | `seen_cb seen_cpa` | `4 123` | 回调 4 次；CPA 入口 123 次（未崩溃） |
| 3 | `votable_off cfg_off limits_off` | `208 2184 2360` | 0xd0（`pps_curr_votable`，64 位指针锚点）、0x888（`config`）、0x938（`limits`） |
| 4 | `config: vbus cur p75 p85` | `11000 5000 0 0` | `target_vbus_mv=11000`、`curr_max_ma=5000`（5A DTBO）；`curr_max_ma_percent` 两档为 0（DT 未提供） |
| 5 | `limits: temp_num normal over hw_vbat warm_vbat tmo ibat3 ibatp` | `7 5000 5000 4540 4130 14888 6400 6400` | `pps_strategy_temp_num=7`、`normal=5000`、`over_high_or_low=5000`、`full_normal_hw_vbat=4540`、`full_warm_vbat=4130`、`timeout_oplus=14888`、`ibat_over_third=6400`、`ibat_over_oplus=6400` |
| 6 | `high[6]`（chip+0x9c0 起 6 项） | `400 5000 4000 3000 4000 5000` | **见 2.1 偏移说明**：实际为 `batt_low_temp0=400` + `high_current0..2 = 5000/4000/3000` + `low_current2/low_current1 = 4000/5000` |
| 7 | `votable: n idx en val eff force` | `32 0 1 5000 4500 0` | `num_votes=32`；`MAX_VOTER` 在槽位 0，`enabled=1`，`value=5000`；`effective_result=4500`；`force_active=0` |
| 8 | `puc ok n` + 6 槽位 | `1 6` + 6 组 | 见 2.2 |
| 9 | `cpa ok n` | `0 0` | CPA 指纹未通过，无表项（见第 3 节） |
| 10 | `chip_lo12 cpa_lo12` | `128 0` | 仅掩码低位，未暴露完整地址 |

### 2.1 `high[6]` 偏移说明（重要）

按 Phase 1 split-BTF，`oplus_pps_limits` 中 `+0x88` 是 **`pps_strategy_batt_low_temp0`**，`high_current0` 从 **`+0x8c`** 开始：

```
limits+0x88 = pps_strategy_batt_low_temp0   → 读得 400
limits+0x8c = pps_strategy_high_current0    → 5000
limits+0x90 = pps_strategy_high_current1    → 4000
limits+0x94 = pps_strategy_high_current2    → 3000
limits+0x98 = pps_strategy_low_current2     → 4000
limits+0x9c = pps_strategy_low_current1     → 5000
limits+0xa0 = pps_strategy_low_current0     → 未采样
```

因此：**高温档电流 high = [5000, 4000, 3000]**；`low_current2=4000`、`low_current1=5000`（`low_current0` 未采，按 5A DTBO 的 `[5000,4000,3000,5000,5000,4000]` 逆序映射推断为 5000）。本版 `LIM_HIGH_CUR0` 宏仍为 0x88（比正确起点早 4 字节），属**已知的读偏移偏差**，不影响 PPS 指纹（指纹用的是 `high[0..5]` 的 1000..6000 值域，400 不命中但其余 5 项命中），下一版应改为 `0x8c`。

### 2.2 `puc` 6 个温区曲线（`chip+0x7f0 → puc_strategy.soc_curves[0].temp_curves[0..5]`）

| 槽位 k | `num` | 首行 `vbus/vbat/ibus`（mV/mV/mA） | 说明 |
| --- | --- | --- | --- |
| 0 | 2 | 11000 / 4140 / 1300 | 有效 |
| 1 | 5 | 11000 / 4150 / 2100 | 有效 |
| 2 | 7 | 11000 / 4150 / 2700 | 有效 |
| 3 | 5 | 11000 / 4470 / 5000 | 有效 |
| 4 | 0 | 0 / 0 / 0 | **无效/跳过**（`num=0` 或 `rows` 未通过 `kaddr_valid`） |
| 5 | 5 | 11000 / 4470 / 5000 | 有效 |

- `puc_ok=1`：`chip+0x7f0` 为合法内核指针；`puc_n=6`（槽位索引推进到 5）。
- 首行 `target_ibus` 最大 5000 mA（槽位 3/5），与 5A 曲线一致；槽位 4 为空（该温区无曲线数据或首指针无效，属正常）。
- 读取的 `vbus/vbat/ibus` 与 BTF（`puc_strategy_data`: `+0x00 vbus`、`+0x04 vbat`、`+0x08 ibus`）一致。

---

## 第 3 节：CPA 采样未通过指纹（`cpa_valid=0`，`seen_cpa=123`）

- `cpa_pre` 在 PPS 充电期间被调用 **123 次**，未崩溃、未告警；但 `cpa_valid` 保持 0、`cpa_n=0`，即以下指纹条件**未同时满足**：
  - `rd32(cpa + 0x328) != 0`（`protocol_supported_type` 位图非零）；
  - 首条表项 `protocol ∈ [1..5]`；
  - 首条表项 `power_mw ∈ [1..200]`。
- 可能原因（待下一版用原始值确认，本轮未改源码）：
  1. `mms + 0x1e0` 读出的 `cpa` 与函数内部 `oplus_mms_get_drvdata(x0)` 的返回值一致，但 `cpa+0x328` 在采样时刻为 0（该位图在充电/协议切换时更新）；
  2. 表项首项 `protocol` 可能为 0（空槽）或不在 1..5；`power_mw` 单位/量纲与 1..200 假设不符；
  3. 读取顺序：`cpa_pre` 在 `oplus_cpa_protocol_get_power` 入口执行，此时调用者可能尚未初始化表项。
- **建议**：下一版在 `cpa_valid==0` 时把 `sup`、`proto0`、`pow0`、`maxpow0` 原始值也存入 stat（仅诊断用），或把首项条件放宽为"任一表项 `protocol∈[1..6]` 且 `power∈[1..200]`"再复测。
- 重要：**CPA 探针 123 次命中零异常**，说明 RCA 修正后的 `mms → cpa`（`+0x1e0`）路径本身是安全的，问题仅在指纹判定阈值。

---

## 第 4 节：`dmesg` 增量审计与清理核验

### 4.1 增量（`raw/dmesg_p3c2_after.txt`，基线 `raw/dmesg_p3c2_before.txt`）

```
baseline_lines 21138 after_lines 20111 matched_at 12192 increment_lines 7918
pps55w_ro_full lines in increment: 8
  [48813.188070] pps55w_ro_full: register cb_kp -> 0
  [48813.189732] pps55w_ro_full: register cpa_kp -> 0
  [48824.128982] pps55w_ro_full: unloaded
  [48848.499907] pps55w_ro_full: register cb_kp -> 0
  [48848.501571] pps55w_ro_full: register cpa_kp -> 0
  [49079.160501] pps55w_ro_full: pps snapshot taken
  [49079.160503] pps55w_ro_full: vot snapshot taken
  [49133.414265] pps55w_ro_full: unloaded
keyword Oops                     0
keyword BUG:                     0
keyword WARNING:                  0
keyword Call trace:              0
keyword CFI failure              0
keyword kCFI                     0
keyword KASAN                    0
keyword Unable to handle kernel  0
avc_denied_module                0
```

- 8 条模块日志 = 2 次加载（cb+cpa 各 register 0）+ 1 次 PC 侧卸载 + 1 次 PPS 态快照（pps/vot 各一条）+ 1 次卸载；**0 条异常**。
- `pps snapshot taken` 与 `vot snapshot taken` 同时打印，说明 `force_bad_fp=0` 下指纹通过、`r_pps`/`r_vot` 拆分正确（`FP_FAIL` 未出现）。

### 4.2 清理核验

| 项 | 结果 |
| --- | --- |
| `lsmod` 无 `pps55w_ro_full` | ✅ |
| `/sys/module/pps55w_ro_full` | ✅ 不存在 |
| `/data/local/tmp/pps55w_ro_full.ko` | ✅ 已删除（`rm -f` rc=0，`ls` 报 No such file） |
| `/data/adb/service.d/` | ✅ 未改动（仅原有 2 个文件） |
| 未刷机 / 未重启 | ✅ |

---

## 第 5 节：结论与下一版修正建议

1. **PPS 正向快照完整**：`cfg_off=0x888`、`limits_off=0x938`、`votable_off=0xd0`、`curr_max_ma=5000`、`MAX_VOTER val=5000`、`effective=4500`、`puc` 5 槽有效（最大 `ibus=5000`）。
2. **`high[6]` 读偏移需修正**：`LIM_HIGH_CUR0` 应为 `0x8c`（当前 0x88 多读了 `batt_low_temp0`），下一版改宏即可。
3. **CPA 指纹需放宽/补诊断**：`seen_cpa=123`、`cpa_valid=0`；建议存 `sup/proto0/pow0` 原始值或改为"任一表项合法即通过"。
4. 本轮未改源码、未重编、未进入 Phase 4；等审查后决定是否做下一版（仅改宏 + CPA 诊断）再上机补采一次 CPA 表。

**Phase 3-C-2 门禁**：本轮到此停止，等审查。
