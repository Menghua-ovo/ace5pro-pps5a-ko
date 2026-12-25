# Phase 4-B5 `LIMIT_FCL_VOTER` 终审（4250 mA 来源判定）

- **结论**：`4250 mA` 来自 **原厂动态 FCL（Fast Charge Limit，电量计/电池保护的快充限流）**，**不是 3A DTBO 独有属性**。它由 `oplus_pps_monitor_work` 内联的 `oplus_pps_set_fcl_curr` 在电池电流爬到 ~4.2 A 后投票，公式含 `/100` 魔数乘法 + `50`（`movz w9,#0x32`）百分比因子并钳位到 ≥1000 mA；DT 的 PPS 节点**没有**任何 FCL 属性，数据来自 gauge（`GAUGE_ITEM_VOL_FCL` / `fcl_support`）。
- 因此 **3A 与 5A DTBO 共用该策略**；现有 25 项补丁已把 `MAX_VOTER/BATT_TEMP_VOTER/STEP_VOTER` 拉到 5000、`limits` 全量放开，剩下的 750 mA 差就是 FCL 本身，**不建议也不必要补第 26 项**。
- 本轮 100% 离线：未执行 `adb`、未碰手机、未改源码与业务仓库。

---

## 第 1 节：`[6885..6960]` 窗口的电流爬坡与 `LIMIT_FCL_VOTER` 启用时刻

### 1.1 关键节点（`raw/dmesg_p4b5_after.txt`）

| 时刻 (s) | 事件 | 数值 |
| --- | --- | --- |
| 6886.431795 | `MAX_VOTER set pps target current` | 3000 mA |
| 6886.448258 | `set_pps_config` | 5500 mV-2000 mA |
| 6886.747238 | `MAX_VOTER` | **5000 mA**（修补生效） |
| 6886.755555 | `set_pps_config` | 7500 mV-2000 mA |
| 6887.53 / 6888.20 / 6888.88 | `set_pps_config` | 7300 / 7400 / 7500 mV-2000 mA |
| 6890.071523 | `LED_ON_VOTER set pps target current` | 4500 mA |
| 6890.07 → 6892.37 | 电流爬坡 | 2500 → 3000 → 3500 → 4000 → **4500 mA** |
| 6893.10 → 6898.71 | 电压爬坡（+40 mV/轮） | 7540 → 7860 mV（4500 mA） |
| 6899.025199 | `MAX_VOTER` | **5000 mA** |
| **6899.411919** | `set_pps_config` | **7860 mV-5000 mA** |
| 6900.11 → 6932.51 | 电压继续 +40 mV/轮 | 7900 → **9740 mV**（5000 mA） |
| 6900.11 | `ibat now` | −456 mA |
| 6912.78 | `ibat now` | −1707 mA |
| 6924.05 | `ibat now` | −3076 mA |
| 6931.09 | `ibat now` | −4013 mA |
| 6932.50 | `set_pps_config` | **9740 mV-5000 mA**（最高电压/电流） |
| 6932.50 | `ibat now` | −4175 mA |
| **6933.197491** | **`LIMIT_FCL_VOTER set pps target current to 4250 mA`** | **首次也是唯一一次启用** |
| 6933.20 | `set_pps_config` | 9740 mV-**4500 mA** |
| 6933.91 | `set_pps_config` / `ibat now` | 9740 mV-4400 mA / **−4313 mA（最负）** |
| 6934.61 | `set_pps_config` | 9740 mV-4300 mA |
| 6935.32 | `set_pps_config` | 9740 mV-**4250 mA** |
| 6936.56 → 6941.97 | `ibat now` 稳定 | −4229 / −4229 / −4199 / −4195 / −4186 / −4210 mA |

### 1.2 精确回答「哪一秒、伴随哪条日志被压到 4250」

- **时刻**：**6933.197491 s**（trace 22:27:50 前后）；
- **日志**：`[ 6933.197491] OPLUS_CHG[PPS](oplus_pps_curr_vote_callback[5756]): LIMIT_FCL_VOTER set pps target current to 4250 mA`；
- **随后**：6933.202483 `set_pps_config:9740mV-4500mA` → 6933.914537 `-4400mA` → 6934.612300 `-4300mA` → 6935.318623 `-4250mA`（每 ~0.7 s 降 100 mA 的软降）；
- **当时状态**：`vbat`（trace 22:27:50）**4.443 V/节**（双电芯 8.886 V）、`temp` **250（25.0 °C）**、`ibat` **−4175 → −4313 mA**（充入）、`ibus` 在 sysfs 上不可读（`usb/current_now` 仅 9–12 mA，不代表真实输入）；`set_pps_config` 电压保持 **9740 mV** 不变——即 FCL 只压**电流**，不动电压。

---

## 第 2 节：`LIMIT_FCL_VOTER` 的全部投票源（`oplus_chg_v2.ko` 离线反汇编）

`xref_fast.py "LIMIT_FCL_VOTER"` → 14 处字符串引用，分布在 5 个函数：

| 函数 | 地址 | 侧 |
| --- | --- | --- |
| `oplus_ufcs_monitor_work` | 0x06d51c / 0x06d540 | UFCS |
| `oplus_ufcs_current_work` | 0x06e5c0 | UFCS |
| `oplus_ufcs_switch_run_flow` | 0x0711f4 | UFCS |
| `oplus_pps_switch_check_work` | 0x0ae870 | PPS（复位票：`vote(v, "LIMIT_FCL_VOTER", 0, 0, 0)`） |
| `oplus_pps_monitor_work` | 0x0b17f8 / 0x0b181c | **PPS（真正投票，本轮 4250 来源）** |

`oplus_pps_monitor_work` 中投票前的计算（`0x0b17d0`–`0x0b1830`）：

```
0x0b17d0: movz w8,#0x851f ; movk w8,#0x51eb,lsl#16   ; w8 = 0x51eb851f  ← 除 100 魔数
0x0b17d8: smull …                                     ; (x / 100)
0x0b17e8: movz w9,#0x32                               ; 50  ← 50% 因子
0x0b17ec: mul  w8, w8, w9                             ; x * 50 / 100
0x0b17f0: cbnz w8, 0x0b180c                           ; 若为 0 → 投 0（不启用）
0x0b180c: sub  w8, w26, w8                            ; 目标电流 - 50% 折减
0x0b1814: movz w9,#0x3e8                              ; 1000（下限）
0x0b1818: sub  w8, w26, w8
0x0b1824: sub  wzr, w8, #0x3e8                        ; 与 1000 比较
0x0b1828: movz w2,#0x1                                ; en = 1
0x0b182c: csel …                                      ; 钳位后投票
```

- 该段紧邻 `0x0b1840` 的 `__func__` 字符串 **`oplus_pps_set_fcl_curr`**（被内联进 `oplus_pps_monitor_work`）；
- 相关模块字符串：`fcl_support is NULL`、`GAUGE_ITEM_VOL_FCL`、`OPLUS_IC_FUNC_GAUGE_GET_FCL_VOLT`、`voocphy_set_fcl[..] batt_curr_limit:[..]`、`$$fcl@@%d,%s,%d`、`fcl_cnt`、`current_fcl` —— **FCL 是电量计（gauge）提供的快充限流/限压数据**，属电池保护策略。

### 2.1 是 3A 独有还是 3A/5A 共用？

| 判据 | 结果 |
| --- | --- |
| PPS 节点 DT 属性里是否有 fcl 相关项 | **没有**（`raw/dt_pps_props.json` 641 个 `oplus,` 属性中无 `fcl`；仅 `oplus,target_vbus_mv` 命中 `limit/vbus` 过滤） |
| FCL 数据来源 | gauge（`GAUGE_ITEM_VOL_FCL` / `fcl_support`）→ **运行期电池数据**，与 DTBO 无关 |
| 5A 日志是否也有该 voter | B1/B2（5A）日志里 `LIMIT_FCL_VOTER` 计数为 0——但同期电流也从未超过 4 A，属**未触发**而非不存在；B3/B4 同样为 0（3A 下电流 ≤3 A / 未起流） |
| 投票函数是否区分 DTBO | 同一 `oplus_pps_monitor_work`，无 3A/5A 分支 |

→ **判定：`4250 mA` 是 3A 与 5A 共用的原厂动态 FCL 策略**，不是 3A 独有属性。

---

## 第 3 节：结项判定建议（不写代码）

1. **现有 25 项补丁已达成 5A DTBO 实质平替**：`MAX_VOTER`、`BATT_TEMP_VOTER`、`STEP_VOTER` 均 5000，`limits` 全量放开，适配器请求 9740 mV / 5000 mA，电池端 −4313 mA / **38.27 W**（2S 估算），与 5A DTBO 实测 46 W 的差距就剩 FCL 这一档（约 750 mA）。
2. **不建议补第 26 项**：FCL 是电量计/电池保护的动态限流（随 FCL 电压与电池状态变化），改它属于绕过电池保护，风险高、且 5A 原厂同样受此限制（5A 实测 46 W 也含此约束）。
3. **建议直接起草 Phase 4 预研结项**：结论 = 「原厂 3A DTBO 下通过 25 项受控可逆写入，达到与 5A DTBO 等效的 PPS 充电能力（请求 9740 mV/5000 mA、电池端 38.27 W），剩余 750 mA 差为原厂共用 FCL 动态限流，不可也不应绕过；全部写入 25/25 可逆还原、零内核异常」。

**Phase 4-B5 FCL 审计门禁**：本轮仅离线分析，未改源码、未重编、未碰手机。
