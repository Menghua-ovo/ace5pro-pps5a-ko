# Phase 4-B4 vs P4-B3/P4-B1 横向比对（为何 B4 在 7300–7460 mV 无法起流）

- **结论**：P4-B3 的 `-2853 mA` 是 **PPS 1:1 bypass（`cp_work_mode=2`）** 下跑出来的，不是 PD Buck；P4-B4 的 PPS 三次尝试（5642–5649 / 5656–5663 / 5670–5677）**全程电池净放电**（`ibat now` 为 **正** 30–373 mA，`curr=-ibat` 为负），触发 `oplus_third_pps_current_check` 的 `curr < ABNORMAL_CURR(200/300)` 连续 4 次 → `PPS_IBAT_ABNOR_VOTER` 置 disable → `exit pps mode`。
- **与 B3 的差异不在 CP 模式**（两者都是 `cp_work_mode=2` bypass，`sc8517 work start/enable` 都有），而在 **起始请求电压**：B4 的 `target_vbus = vbat + ~230 mV` 因 `vbat` 读数瞬时跌到 **6770 mV** 而算出 **7000 → req 7300 mV**，这个电压**贴着电池电压**，无法把电流推入电池；电流为 0 → 异常计数 4 次（约 2.5 s）→ 退出，**电压来不及像 B3 那样一路爬到 9160 mV**。
- 本轮 100% 离线：未执行 `adb`、未碰手机、未改源码与业务仓库。

---

## 第 1 节：P4-B3（-2853 mA 段）的 PPS 握手序列

**窗口**：`raw/dmesg_p4b3_after.txt`，模块 4651.66 加载、4787.45 卸载；`ibat` 最负值 **-3011 mA @4595.37**，-2853 mA 出现在 4556–4562 段与 4693–4719 段。

### 1.1 会话边界

```
[ 4618.937733] set pps_charging=false          ← 上一段结束
[ 4671.295830] set pps_online=true             ← 会话 1 开始
[ 4674.292546] set pps_charging=true
[ 4681.302283] set pps_charging=false          ← 会话 1 结束（~7 s）
[ 4689.919789] set pps_online=true             ← 会话 2 开始（本段 -2853 mA 所在）
[ 4693.006485] set pps_charging=true
[ 4719.357693] set pps_charging=false          ← 会话 2 结束（~26 s）
```

### 1.2 会话 2 的完整链路（节选）

```
[ 4693.001754] OPLUS_CHG[PPS](oplus_pps_charge_start): cp_work_mode=2, vbat=7484, cp_vin=7573
[ 4693.006890] OPLUS_CHG[ADSP](oplus_chg_set_pps_config): 7700mV-2500mA
[ 4693.200613] ... 7700mV-3000mA
[ 4693.875416] oplus_third_pps_target_voltage_check: last_vol_set_mv=7700, vtarget_mv=8596, vbus_min=7546, Itarget=3000
[ 4693.876565] ... 7740mV-3000mA
[ 4694.594416] ... last_vol_set_mv=7740, vtarget_mv=8642, vbus_min=7592, Itarget=3000
[ 4694.595323] ... 7780mV-3000mA
[ 4695.986786] ... last_vol_set_mv=7820, vtarget_mv=8686, vbus_min=7636, Itarget=3000
[ 4696.702585] ... 7900mV-3000mA
[ 4697.397985] ... last_vol_set_mv=7900, vtarget_mv=8734, vbus_min=7684, Itarget=3000
...
[ 4555.537577] OPLUS_CHG[PPS](oplus_pps_check_ibat_safety): ibat now :-2678
[ 4555.546805] ... oplus_chg_set_pps_config: 9040mV-3000mA
[ 4556.782372] ibat now :-2857
[ 4561.650939] ibat now :-2900
[ 4563.823514] ibat now :-2994
[ 4564.919760] ibat now :-3000
[ 4567.088294] ibat now :-2979
```

**结论（回答硬问题 1）**：**-2853 mA 是 PPS 1:1 bypass 下的真实充入**——`cp_work_mode=2`（bypass，与双电芯串联 1:1 相符）、`last_vol_set_mv` 从 7700 一路 +40 mV 爬到 **9160 mV**、`Itarget=3000`、`ibat now` 负值（-2678…-3011 mA）。不是 PD Buck。

### 1.3 B3 vs B4 逐行差异

| 项 | P4-B3（成功，-2853 mA） | P4-B4（失败，净放电） |
| --- | --- | --- |
| `cp_work_mode` | 2（bypass） | 2（bypass） |
| `vbat` 起点 | 7484 mV | 7372 mV（随后跌到 6770） |
| `target_vbus` 起点 | 7800 mV | 7600 mV → **7000 mV** |
| `req_vol` 起点 | 7500 mV | 7500 mV → **7300 mV** |
| `Itarget` | **3000**（MAX_VOTER=3000，未改） | **4500/5000**（本轮已改 MAX_VOTER/BATT_TEMP/STEP=5000） |
| 电压爬升 | 7700 → **9160 mV**（+40 mV/轮，约 26 s） | 7300 → **7460 mV**（4 轮后退出，约 2.5 s） |
| `ibat now` | **-2678 … -3011 mA**（充入） | **+373 / +68 / +74 / +31 / -97 mA**（净放电） |
| 结果 | 稳定充电 | `curr_abnormal=4` → 退出 |

---

## 第 2 节：P4-B4 两处反常点

### 2.1 `target_vbus=7000` 是怎么算出来的

`5656.0–5658.5` 的 `charge_start` 日志：

```
[ 5656.414186] cp_work_mode=2, vbat=7372, cp_vin=5445
[ 5656.414197] cp_vin=5445, target_vbus=7600, update_size=2000, req_vol=7500
[ 5657.194813] cp_work_mode=2, vbat=6770, cp_vin=7448
[ 5657.194823] cp_vin=7448, target_vbus=7000, update_size=200, req_vol=7300
[ 5657.877064] cp_work_mode=2, vbat=6934, cp_vin=7257
[ 5658.410615] cp_work_mode=2, vbat=7186, cp_vin=7192
```

三组数据横向看 `target_vbus - vbat`：

| 来源 | vbat | target_vbus | 差值 |
| --- | --- | --- | --- |
| B4 | 7372 | 7600 | **+228** |
| B4 | **6770** | **7000** | **+230** |
| B4 | 7632 | 7900 | +268 |
| B3 | 7544 | 7800 | +256 |
| B3 | 7288 | 7500 | +212 |
| B1（5A） | 8728 | 9000 | +272 |
| B1 | 7916 | 8200 | +284 |

→ **`target_vbus ≈ vbat + 约 230–280 mV`**（固定余量，跟随当前 `vbat` 读数）；`req_vol` 由 `target_vbus` 与 `update_size` 决定（B4 第一次 `target=7600/update=2000 → req=7500`；第二次 `target=7000/update=200 → req=7300`；第三次 `target=7900/update=2000 → req=7500`）。

**关键点**：`5657.19` 的 `vbat=6770` 是一次**瞬时跌落**（前一拍 7372、后一拍 6934/7186），`target_vbus` 被拉到 **7000**，`req_vol` 降到 **7300 mV**——**低于电池实际电压（~7.37 V）**，于是适配器被要求输出一个"低于电池电压"的档位，自然无法起流。

（反汇编侧：`oplus_pps_charge_start` 已被内联进 `oplus_pps_monitor_work`，其 `target_vbus=%d, update_size=%d, req_vol=%d` 打印点在 `0x0b29b4`/`0x0b29e0` 附近，由 `vbat` 与固定余量算出，与上表一致。）

### 2.2 `cp-sc8517` 是否真的开启

```
[ 5656.103043] VIRTUAL_CP: cp-sc8517:0: set work mode to bypass
[ 5656.104737] VIRTUAL_CP: cp-adsp: set work mode to bypass
[ 5656.107072] sc8517: sc8517_set_chg_auto_mode: enable = 1
[ 5656.107304] sc8517: get auto mode value = 0
[ 5657.877651] VIRTUAL_CP: cp-virtual:1: no strategy
[ 5657.878644] sc8517: sc8517_cp_set_work_start: sc8517-charger work start, data = 0x78
[ 5657.878903] sc8517: sc8517_set_chg_enable: enable
[ 5658.417886] sc8517: sc8517_dump_reg_in_err_issue: SC8517_REG_09 --> 09~0E[0x00 0x00 0x00 0x00 0x00 0x00]
```

- **CP 确实被开启**：`work start, data = 0x78` + `set_chg_enable: enable`（5657.878）；
- 但 `oplus_vc_strategy_alloc` 仍报 `can't get cp strategy type, rc=-22` → `cp-virtual:1: no strategy`；`sc8517_cp_get_func: this func(=318/313/314/307/321) is not supported` 多次出现；**`SC8517_REG_09 --> 09~0E` 读出全 0x00**（寄存器读回全零，通信/状态异常）。
- 该组日志在 B3 同样存在（B3 亦有 `work stop/enable=false` 与 `auto_mode` 切换），**不是 B4 独有**。

### 2.3 第 3 次重试（5669.35–5677.75）的 `set_pps_config` 与退出

```
[ 5669.351630] gauge_update_work: current = -1449, recovery=3
[ 5669.351636] retry to recovery the pps charging!
[ 5669.351641] PPS_IBAT_ABNOR_VOTER set pps disable to false
[ 5670.128310] MAX_VOTER set pps target current to 5000 mA
[ 5670.131710] pdo[4]: voltage[5000-11000mV, max current[5000mA] ; pdo[5] 5-20V/3.4A ; final max_curr=5000
[ 5670.135514] set_pps_config: 5500mV-2000mA
[ 5670.511264] charge_start: target_vbus=7900, update_size=2000, req_vol=7500 (vbat=7632)
[ 5671.792343] set pps_charging=true
[ 5671.792542] LED_ON_VOTER set pps target current to 4500 mA
[ 5671.792787] set_pps_config: 7500mV-2500mA
[ 5672.678024] ... 7500mV-3500mA
[ 5673.365575] ... 7500mV-4000mA
[ 5674.070510] ... 7500mV-4500mA
[ 5674.773373] ... 7500mV-5000mA
[ 5675.478517] last_vol_set_mv=7500, vtarget_mv=9174, vbus_min=7424, Itarget=5000 ; count.curr_abnormal=1
[ 5676.176675] ibat now :31 ; count.curr_abnormal=2 ; set 7580mV-5000mA
[ 5676.885520] count.curr_abnormal=3 ; set 7620mV-5000mA
[ 5677.582146] ibat now :-97
[ 5677.590326] current abnormal continues, exit pps but allow recovery
[ 5677.590340] PPS_IBAT_ABNOR_VOTER set pps disable to true
[ 5677.590347] count.curr_abnormal=4
[ 5677.751735] pps charge not allow or disable, exit pps mode
```

- 第 3 次重试与第 1、2 次**完全同型**：`Itarget` 已到 5000、`last_vol_set_mv` 只爬到 7620 mV 就被 `curr_abnormal=4` 打断；
- `LED_ON_VOTER` 在 5671.79 被置 **4500 mA**（不是 0）；
- `ibat now` 全程 **+373 / +68 / +74 / +31 / -97**（净放电或接近 0），对应 `curr = -ibat` 为负 → 触发异常。

---

## 第 3 节：根因归纳

1. **B3 的 -2853 mA 是 PPS 1:1 bypass 真实充入**（`last_vol_set` 9160 mV、`Itarget` 3000、`ibat` -2853…-3011）。
2. **B4 的 PPS 三次尝试都在 `ibat` 净放电状态下运行**：`curr = -ibat` 为负（-366/-350/-274/-213）→ 小于 `ABNORMAL_CURR`（200/300）→ `curr_abnormal` 累计到 4 → `PPS_IBAT_ABNOR_VOTER` → 退出 → 5 s 后 recovery → 循环。
3. **起点电压太低是关键**：`target_vbus = vbat + ~230 mV`；B4 的 `vbat` 在 5657.19 瞬时跌到 **6770 mV**，算出 `target_vbus=7000`、`req_vol=7300`，**低于电池实际电压**；即使后面升到 7460–7620 mV 也只比电池高一点，电流起不来，4 个异常计数（≈2.5 s）就把循环打断了，**没有机会像 B3 那样用 26 s 爬到 9.16 V**。
4. **CP 不是本轮差异点**：B3/B4 都是 `cp_work_mode=2` bypass；B4 的 `sc8517 work start / enable` 也确实执行了（`data=0x78`），只是 `SC8517_REG_09` 读回全 0 且 `cp-virtual:1: no strategy`——B3 同样存在。
5. 因此**不是 voter 上限问题**（B4 的 `MAX_VOTER/BATT_TEMP/STEP` 都已 5000，`Itarget` 已到 4500–5000），也不是「2:1 分压」问题（双电芯串联 1:1 正确）；**是起始请求电压过低导致起不了流、被驱动自身电流保护打断**。

**下一步建议（待你拍板）**：若要验证，需要让 PPS 的起始 `target_vbus` 有足够余量（例如先让电池静置/降低负载，或从 `vbat+500~800 mV` 起步），观察 `ibat` 是否转负并让 `last_vol_set` 爬升；这属于 PPS 请求档位逻辑，不在现有 25 项写入范围内。

**Phase 4-B4 比对门禁**：本轮仅离线分析，未改源码、未重编、未碰手机。
