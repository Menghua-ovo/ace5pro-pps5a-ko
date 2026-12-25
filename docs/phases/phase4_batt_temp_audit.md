# Phase 4 `BATT_TEMP_VOTER` 票源离线审计（BTF + 反汇编 + DT 对照）

- 结论：**修正上一轮结论**——`oplus_pps_monitor_work` 中 `x19` 是 `work` 指针（`chip+0x190`），不是 `chip`；因此 `[x19, #0x6c0]` 实为 `chip+0x850 = temperature_strategy`，`[x19, #0x83c]` 实为 `chip+0x9cc = limits+0x94 = pps_strategy_high_current2`。**`BATT_TEMP_VOTER` 在常温分支直接取 `limits+0x70`（`oplus,pps_strategy_normal_current`）**，你上一轮的判断 ② 成立：3A 下 `patch_over_limits=0` 未改 `0x70` 是 `BATT_TEMP_VOTER=3000` 的直接原因之一。
- 设备 DT 的 PPS 节点**没有** `oplus,temperature_strategy_name` / `oplus,temperature_strategy_data` 属性 → `temperature_strategy` 为 NULL，`oplus_chg_strategy_get_data` 路径不会生效，票值完全由 `limits` 四个电流字段按温区选择。
- 全程 100% 离线：未执行 `adb`、未碰手机、未改源码与业务仓库。

---

## 第 1 节：BTF 精确解码（含基址修正）

### 1.1 基址修正（关键）

`oplus_pps_monitor_work` 序言（`raw/disas_pps_monitor_work.txt`）：

```
0x0af30c: sub  x24, x0, #0x140     ; x24 = chip - 0x140
0x0af310: mov  x19, x0             ; x19 = work 指针（不是 chip）
0x0af318: sub  x20, x0, #0x190     ; x20 = chip
```

`work` 即 `chip + 0x190`（Phase 1 已证 `monitor_work` 位于 `chip+0x190`）。所以 `[x19, #imm]` 要换算成 `chip + 0x190 + imm`。

### 1.2 两个关键字段的真实归属

| 反汇编地址 | 原样 | 换算后 chip 偏移 | BTF 字段 |
| --- | --- | --- | --- |
| `0x0affc4: ldr x0, [x19, #0x6c0]` | work+0x6c0 | **chip+0x850** | **`temperature_strategy`（`struct oplus_chg_strategy *`）** |
| `0x0aff9c: ldr w22, [x19, #0x83c]` | work+0x83c | **chip+0x9cc = limits+0x94** | **`pps_strategy_high_current2`** |
| `0x0aff78: ldr w22, [x19, #0x818]` | work+0x818 | **chip+0x9a8 = limits+0x70** | **`pps_strategy_normal_current`** |
| `0x0aff90: ldr w22, [x19, #0x840]` | work+0x840 | chip+0x9d0 = limits+0x98 | `pps_strategy_low_current2` |
| `0x0aff1c: ldr w22, [x19, #0x85c]` | work+0x85c | chip+0x9ec = limits+0xb4 | `pps_strategy_over_high_or_low_current` |
| `0x0aff84: ldr w8, [x19, #0x828]` | work+0x828 | chip+0x9b8 = limits+0x80 | `pps_strategy_batt_low_temp2`（温度阈值，比较用） |

### 1.3 `struct oplus_pps` 里全部策略指针

| chip 偏移 | 字段 |
| --- | --- |
| +0x7e8 | `oplus_curve_strategy` |
| +0x7f0 | `third_curve_strategy` |
| +0x7f8 | `<base_str:407897>`（`struct oplus_chg_strategy *`） |
| +0x800 | `vfa_strategy` |
| +0x808 | `ccd_strategy` |
| +0x840 | `oplus_lcf_strategy` |
| +0x848 | `third_lcf_strategy` |
| **+0x850** | **`temperature_strategy`**（本轮重点） |
| +0x858 / +0x860 / +0x868 | `temperature_strategy_name` / `temperature_strategy_data` / `_size` |

（除 `0x7e8/0x7f0/0x7f8/0x800/0x808/0x840/0x848/0x850` 外无其它策略对象。）

---

## 第 2 节：票源执行路径与 DT 对照

### 2.1 反汇编路径（`oplus_pps_monitor_work`）

```
0x0aff1c: ldr w22, [x19,#0x85c]   ; over_high_or_low (limits+0xb4)
0x0aff4c: ldr w22, [x19,#0x83c]   ; high_current2   (limits+0x94)
0x0aff78: ldr w22, [x19,#0x818]   ; normal_current  (limits+0x70)   ← 常温分支
0x0aff84: ldr w8,  [x19,#0x828]   ; batt_low_temp2  (limits+0x80)
0x0aff8c: b.le  0xaff9c
0x0aff90: ldr w22, [x19,#0x840]   ; low_current2    (limits+0x98)
0x0aff9c: ldr w22, [x19,#0x83c]   ; high_current2   (limits+0x94)
...
0x0affc4: ldr x0, [x19,#0x6c0]    ; temperature_strategy (chip+0x850)
0x0affc8: cbz x0, 0xaffe4         ; 为 NULL 则跳过策略取值
0x0affd0: bl oplus_chg_strategy_get_data
0x0affd4: ldr w8, [sp,#0x20]      ; 策略返回的电流值
0x0affe4: sub wzr, w22, #0x0 ; b.le 0xb00a0   ; <=0 则不投票
0x0afffc: mov w3, w22
0x0b0004: bl vote(... "BATT_TEMP_VOTER", 1, w22, 0)
```

即：**`BATT_TEMP_VOTER` 的票值 = `temperature_strategy` 的返回值（若非 NULL）否则 = 按温区选出的 `limits` 电流字段**；本机 22 °C 走常温分支 → `limits+0x70`（3000 in 3A）。

### 2.2 DT 属性对照

| 结构字段 | chip 偏移 | DT 属性 | 3A 值 | 5A 值 |
| --- | --- | --- | --- | --- |
| `temperature_strategy`（name/data） | +0x850 | `oplus,temperature_strategy_name` / `oplus,temperature_strategy_data` | **DT 中不存在 → NULL** | 同 |
| `normal_current` | limits+0x70 | `oplus,pps_strategy_normal_current` | **3000** | 5000 |
| `high_current0..2` | limits+0x8c..0x94 | `oplus,pps_strategy_high_current` | 3000/3000/2000 | 5000/4000/3000 |
| `low_current2..0` | limits+0x98..0xa0 | 同上（逆序映射） | 3000/3000/3000 | 4000/5000/5000 |
| `over_high_or_low_current` | limits+0xb4 | `oplus,pps_over_high_or_low_current` | 3000 | 5000 |
| `batt_low_temp2`（阈值） | limits+0x80 | `oplus,pps_strategy_batt_low_temp` | — | — |

（DT 属性集合来自 `raw/dt_pps_props.json`：`oplus,pps_strategy_normal_current`、`oplus,pps_strategy_high_current`、`oplus,pps_strategy_batt_high_temp`、`oplus,pps_charge_strategy_soc/temp` 等均在，**唯独没有 `temperature_strategy_name/data`**。）

---

## 第 3 节：受控可逆修补草案（不写代码）

### 3.1 需要新增的 u32 写入

| 项 | 偏移 | 白名单（写前） | 目标 | 说明 |
| --- | --- | --- | --- | --- |
| A（已在本轮源码中移入默认项） | `limits+0x70` | `==3000` | 5000 | 常温 `BATT_TEMP_VOTER` 票源 |
| B（可选，`patch_over_limits`） | `limits+0xb4` | `==3000` | 5000 | 高温/低温分支票源 |
| C（已有） | `limits+0x8c..0x94` | `[1000..5000]` | 5000/4000/3000 | 中低温分支票源 |
| D（已有） | `limits+0x98..0xa0` | `[1000..5000]` | 4000/5000/5000 | 低温分支票源 |
| E | `chip+0x850` | **只读判定**：必须 `== NULL`（本机为 NULL）；非 NULL 时**不写**、仅在 `stat` 报告 | — | 策略对象不可直接改 u32 |
| F | `limits+0x80` 等温度阈值 | **永不触碰** | — | 仅用于只读指纹比较 |

**新增写入条数**：A 1 条（已纳入）；若同时开 `patch_over_limits` 则 +B 1 条 + `ibat_over` 2 条。当前 3A 全量 `plan_writes` 预计 **13 → 18**（+A 1、+4 个 4490 mV puc 主档行），开 `patch_over_limits` 再 +3 → 21。

### 3.2 `g_bak[256]` 容量

- 现有上限 256，本轮全量写入最多约 21 条（含 13+ 项），**余量充足**（21/256 ≈ 8%）；
- 即使未来把 6 个 SOC × 6 温区所有 `ibus==3000` 行全部抬升（理论 ≤ 144 行）+ 其它 10 条 ≈ 154 条，仍在 256 内；
- 保持 fail-closed：`g_bak_n >= 256` 立即 `-ENOSPC` → `rollback_all()`。

### 3.3 只读指纹防误写（避免触碰温度阈值）

1. **只写电流字段**：白名单仅 `limits+0x70`、`0x8c..0xa0`、`0xb4`、`0xe0/0xe4`、`rows+8`（`target_ibus`）、CPA `+4/+8/+0xc`；温度阈值（`0x74..0x88`）、`vbat`（`0xc4/0xc8`）、`timeout`（`0xdc`）、`batt_low_temp0`（`0x88`）永不进入写入列表。
2. **值域指纹**：写入前必须 `cur == 3000`（或 `4400→6400` 白名单），且 `cur < target`；`puc` 行还要求 `vbus==11000 && vbat∈[3800,4495] && ibus==3000`。
3. **策略对象只读**：`temperature_strategy` 只做 `kaddr_valid` + 是否 NULL 的判定，**不写**；若未来非 NULL，先在 `stat` 输出其返回值，再决定是否纳入。
4. **还原**：所有写入走 `patch_u32` 备份 + `rollback_all()` 逆序还原，`module_exit` 打印 `restored_ok/restored_fail`；`force_bad_fp=1` 与 `dry_run=1` 均零写入。
5. **验证顺序建议**：先在 27% 电量（非恒压段）下 `dry_run=1` 看 `plan_writes` 与 `BATT_TEMP_VOTER` 票源；确认后 `dry_run=0` 实测；预期 `BATT_TEMP_VOTER` 从 3000 → 5000，`effective` 才能上到 5000。

**门禁**：本轮仅离线审计，未改源码、未碰手机；等你确认是「一步补齐重编再测」还是「先测当前版」。
