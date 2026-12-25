# Phase 4-B4 55W 未起流根因分析（离线，基于 `raw/p4b4_trace.txt` + `raw/dmesg_p4b4_after.txt`）

- **结论**：55W 未达成的根因**不是 voter 上限、也不是缺 DTBO 字段**，而是「第三方 PPS 适配器路径 + 电荷泵 bypass」导致**电池实际电流只有 0.2–0.4 A**，触发 PPS 驱动自带的电流异常保护（`oplus_third_pps_current_check`，`curr < ABNORMAL_CURR`），连续 4 次后由 **`PPS_IBAT_ABNOR_VOTER`** 置 `pps_disable`，`oplus_pps_monitor_work` 执行 `exit pps mode`，随后每 ~5 s recovery 重试，形成 `STEP_VOTER 5000 ↔ 0` 的来回跳变。
- 适配器能力是够的：`pdo[4] voltage[5000-11000mV] max current[5000mA]`（= 55W APDO），`final max_curr=5000`；我们也已把 `set PPS power` 打到 **55000 mW**。
- 全程 100% 离线：未执行 `adb`、未碰手机、未改源码与业务仓库。

---

## 第 1 节：trace 逐点展开（22:06:10–22:07:05，`raw/p4b4_trace.txt`）

> `ut=`（`usb/real_type`）在本机 sysfs 中**不存在**，43 个采样点全为空；`real_type` 只能从 dmesg 的 `MMS_WIRED ... real_type=` 读（见第 2 节）。

| 时间 | uv(V) | ui(mA) | bv(V) | bi(mA) | MAX | BT | STEP | LED | ADP | IC | effective |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 22:06:10 | 4.941 | 106 | 3.637 | 271 | 3000 | 3000 | 0 | 0 | 0 | 13700 | 3000 MAX_VOTER |
| 22:06:12 | 0.038 | 9 | 3.605 | 427 | 3000 | 3000 | 0 | 0 | 0 | 13700 | 3000 MAX_VOTER |
| 22:06:14 | 0.034 | 9 | 3.628 | 325 | 3000 | 3000 | 0 | 0 | 0 | 13700 | 3000 MAX_VOTER |
| 22:06:16 | 0.034 | 9 | 3.590 | 476 | 3000 | 3000 | 0 | 0 | 0 | 13700 | 3000 MAX_VOTER |
| 22:06:18 | 5.441 | 6 | 3.528 | 586 | **5000** | **5000** | 0 | 0 | 0 | 13700 | 5000 MAX_VOTER |
| 22:06:21 | 7.409 | 12 | 3.697 | 8 | 5000 | 5000 | **5000** | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:23 | 7.417 | 9 | 3.695 | 60 | 5000 | 5000 | 5000 | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:25 | 7.497 | 9 | 3.741 | −103 | 5000 | 5000 | 5000 | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:27 | 0.038 | 9 | 3.631 | 462 | 5000 | 5000 | **0** | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:29 | 0.012 | 9 | 3.641 | 325 | 5000 | 5000 | 0 | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:31 | 5.041 | 1344 | 3.636 | 654 | 5000 | 5000 | 0 | 0 | 0 | 13700 | 5000 MAX_VOTER |
| 22:06:33 | 7.248 | 12 | 3.385 | 1152 | 5000 | 5000 | 0 | 0 | 0 | 13700 | 5000 MAX_VOTER |
| 22:06:36 | 7.204 | 12 | 3.606 | 419 | 5000 | 5000 | **5000** | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:38 | 7.230 | 9 | 3.620 | 366 | 5000 | 5000 | 5000 | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:40 | 7.413 | 9 | 3.663 | 204 | 5000 | 5000 | **0** | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| **22:06:43** | **8.772** | 1487 | 3.921 | −1030 | 5000 | 5000 | 0 | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| **22:06:45** | 8.717 | **1987** | 3.836 | −890 | 5000 | 5000 | 0 | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:47 | 5.446 | 6 | 3.816 | −719 | 5000 | 5000 | 0 | 0 | 0 | 13700 | 5000 MAX_VOTER |
| 22:06:49 | 7.410 | 12 | 3.710 | 81 | 5000 | 5000 | **5000** | 4500 | 0 | 13700 | 4500 LED_ON_VOTER |
| 22:06:51 | 7.401 | 9 | 3.713 | 74 | 5000 | 5000 | 5000 | 0 | 0 | 13700 | 5000 MAX_VOTER |
| 22:06:53 | 7.464 | 9 | 3.742 | −22 | 5000 | 5000 | 5000 | 0 | 0 | 13700 | 5000 MAX_VOTER |
| 22:06:55 | 5.097 | 747 | 3.703 | 109 | 5000 | 5000 | 0 | 0 | 0 | 13700 | 5000 MAX_VOTER |
| 22:06:57 | 5.084 | 894 | 3.791 | −261 | 5000 | 5000 | 0 | 0 | 0 | 13700 | 5000 MAX_VOTER |
| 22:06:59 | 5.072 | 894 | 3.793 | −263 | 5000 | 5000 | 0 | 0 | 0 | 13700 | 5000 MAX_VOTER |

**关键核对**：

1. **`8.772 V` 与 `1987 mA` 不在同一采样点**：8.772 V 出现在 22:06:43（同点 ui=1487 mA），1987 mA 出现在 22:06:45（同点 uv=8.717 V）。**峰值功率 17.32 W = 8.717 V × 1.987 A（22:06:45）**，上一份报告把 8.772 V 与 1987 mA 相乘属跨点误算，特此更正。
2. `STEP_VOTER` 的 `5000 ↔ 0` **不是电压跌落造成的**：22:06:27–29 的 `uv=0.038/0.012` 是**拔线**（真断开）；22:06:40、22:06:43–45 的 `uv=7.2–8.7 V` 仍在充电，`STEP_VOTER=0` 是 **PPS 驱动主动 exit** 的结果（见第 2 节 5663.5–5664.2）。
3. `ADAPTER_MAX_POWER` 全程 `en=0 v=0`，`IC_VOTER` 恒 13700，`LED_ON_VOTER` 在 PPS 期间 `en=1 v=4500`，`effective` 只在 4500/5000 之间切换——**不是当前电流瓶颈**（实际 ui 只有 1.5–2 A）。

---

## 第 2 节：dmesg 窗口（[5635..5735] s）关键日志

### 2.1 适配器能力（回答硬问题 1）

```
[ 5656.100520] [ERROR]: OPLUS_CHG[PPS]([oplus_pps_switch_check_work][2095]): pdo[4]: voltage[5000-11000mV,  max current[5000mA]
[ 5656.100523] [INFO]:  ... adapter max_curr = 5000
[ 5656.100525] [ERROR]: ... pdo[5]: voltage[5000-20000mV,  max current[3400mA]
[ 5656.100828] [INFO]:  ... final max_curr = 5000
```

→ 适配器 APDO：**pdo[4] 5–11 V / 5 A（= 55 W）**、pdo[5] 5–20 V / 3.4 A；`final max_curr=5000`。**适配器能力足够 55W**。

### 2.2 `oplus_pps` 实际请求的 `target_vbus/target_ibus`（回答硬问题 2）

```
[ 5656.107860] OPLUS_CHG[ADSP](oplus_chg_set_pps_config): oplus_chg_set_pps_config:5500mV-2000mA
[ 5656.414186] OPLUS_CHG[PPS](oplus_pps_charge_start): cp_work_mode=2, vbat=7372, cp_vin=5445
[ 5656.414197] ... cp_vin=5445, target_vbus=7600, update_size=2000, req_vol=7500
[ 5656.414404] ... oplus_chg_set_pps_config:7500mV-2000mA
[ 5657.194823] ... cp_vin=7448, target_vbus=7000, update_size=200, req_vol=7300
[ 5658.418176] ... oplus_chg_set_pps_config:7300mV-2500mA
[ 5659.319760] ... 7300mV-3000mA
[ 5660.022782] ... 7300mV-3500mA
[ 5660.726913] ... 7300mV-4000mA
[ 5661.433288] ... 7340mV-4500mA   ← 电流请求已到 4500 mA（LED_ON_VOTER）
[ 5662.133474] ... 7380mV-4500mA
[ 5662.838409] ... 7420mV-4500mA
[ 5663.541664] ... 7460mV-4500mA
```

- 请求电压只有 **7.3–7.46 V**（`target_vbus=7600`、`req_vol=7300`，随后每次 +40 mV 爬升），**不是 11 V**；
- 请求电流已到 **4500 mA**（MAX_VOTER 5000 也被 `LED_ON_VOTER 4500` 压到 4500），但**实测电池电流 ibat 只有 26–566 mA**（`oplus_pps_check_ibat_safety: ibat now :566/468/366/322/274/43/-41/-155`）；
- **`oplus_pps_switch_check_work: oplus_pps_adapter=false`** → 走的是**第三方 PPS 路径**（非 OPPO 自家 PPS 适配器）。

### 2.3 电荷泵与 ADC 状态（真正的瓶颈）

```
[ 5656.103043] OPLUS_CHG[VIRTUAL_CP](oplus_chg_vc_set_work_mode): cp-sc8517:0: set work mode to bypass
[ 5656.104737] OPLUS_CHG[VIRTUAL_CP](oplus_chg_vc_set_work_mode): cp-adsp: set work mode to bypass
[ 5654.736848] OPLUS_CHG[VIRTUAL_CP](oplus_vc_strategy_alloc): can't get cp strategy type, rc=-22
[ 5657.877651] OPLUS_CHG[VIRTUAL_CP](oplus_chg_vc_set_work_start): cp-virtual:1: no strategy
[ 5658.417895] OPLUS_CHG[VIRTUAL_CP](oplus_chg_vc_reg_dump): child ic[1] reg dump error, rc=-524
[ 5658.418166] OPLUS_CHG[VIRTUAL_CP](oplus_chg_vc_set_iin_no_strategy): can't get cp[1] work status, rc=-524
[ 5656.104799] OPLUS_CHG[PPS](oplus_pps_switch_check_work): enable the adc failed, rc = -524
[ 5656.104815] OPLUS_CHG[PPS](oplus_pps_switch_check_work): Can't get Ibus, monitor Ibat in current_check
```

- **电荷泵被设为 `bypass`**（sc8517 与 adsp 两个 CP 都是），且 `oplus_vc_strategy_alloc` 返回 **rc=-22**（`can't get cp strategy type`）→ `cp-virtual:1: no strategy`；
- ADC 使能失败 `rc=-524` → **拿不到 Ibus**，电流检查退化为看 Ibat。

### 2.4 `STEP_VOTER` 归零的精确退出原因（回答硬问题 3）

```
[ 5661.433263] OPLUS_CHG[PPS](oplus_third_pps_current_check): curr=-366, little than ABNORMAL_CURR
[ 5661.433269] OPLUS_CHG[PPS](oplus_third_pps_target_voltage_check): count.curr_abnormal=1
[ 5662.133457] ... curr=-350, little than ABNORMAL_CURR ; count.curr_abnormal=2
[ 5662.838398] ... curr=-274, little than ABNORMAL_CURR ; count.curr_abnormal=3
[ 5663.541604] ... curr=-213, little than ABNORMAL_CURR
[ 5663.541637] ... current abnormal continues, exit pps but allow recovery
[ 5663.541648] OPLUS_CHG[PPS](oplus_pps_disable_vote_callback): PPS_IBAT_ABNOR_VOTER set pps disable to true
[ 5663.541653] ... count.curr_abnormal=4
[ 5663.704262] OPLUS_CHG[PPS](oplus_pps_monitor_work): pps charge not allow or disable, exit pps mode
[ 5663.704291] OPLUS_CHG[PPS](oplus_pps_set_charging): set pps_charging=false
[ 5663.705408] OPLUS_CHG[PPS](oplus_pps_cp_watchdog_enable): pps set cp watchdog time to 0ms
[ 5664.174229] OPLUS_CHG[PPS](oplus_pps_set_online): set pps_online=false
[ 5664.213841] OPLUS_CHG[CPA](oplus_cpa_set_current_protocol_type): set current_protocol_type to PD
[ 5666.183935] OPLUS_CHG[PPS](oplus_pps_gauge_update_work): current = -1030, recovery=0, pd_pps is disable by the PPS_IBAT_ABNOR_VOTER
[ 5669.351630] OPLUS_CHG[PPS](oplus_pps_gauge_update_work): current = -1449, recovery=3
[ 5669.351636] OPLUS_CHG[PPS](oplus_pps_gauge_update_work): retry to recovery the pps charging!
[ 5669.351641] OPLUS_CHG[PPS](oplus_pps_disable_vote_callback): PPS_IBAT_ABNOR_VOTER set pps disable to false
[ 5670.128310] OPLUS_CHG[PPS](oplus_pps_curr_vote_callback): MAX_VOTER set pps target current to 5000 mA
```

- **退出原因**：`oplus_third_pps_current_check` 连续 4 次判定 `curr < ABNORMAL_CURR` → `count.curr_abnormal >= 4` → **`PPS_IBAT_ABNOR_VOTER` 置 disable** → `oplus_pps_monitor_work` 执行 `exit pps mode` → `set pps_charging=false` → 协议退回 PD；`STEP_VOTER` 随之归零。
- **恢复**：`oplus_pps_gauge_update_work` 每 ~1 s 计 `recovery`，到 3 次（5669.35）→ `retry to recovery the pps charging!` → 清 disable → 重新 `MAX_VOTER set pps target current to 5000 mA` → 再次进入同一循环（对应 trace 里 `STEP_VOTER` 的 5000 ↔ 0）。
- 第一次插拔（5646.7–5647.4）同样：`curr=-43 / 0 / 41` → `count.curr_abnormal=1/2/3` → 562 行前的同类路径。

### 2.5 是否有其它未改的 3A 隐藏字段（回答硬问题 4）

- **未见**任何 `pps_ibus_over`、CP 过流门限、适配器电流上限报错；`adapter max_curr=5000`、`final max_curr=5000` 均已放开；
- `oplus_cpa_protocol_set_power: set PPS power to 55000` 已生效（CPA 的 55 W 请求已打到）；
- 与 3A/5A 对比：`VIRTUAL_CP ... can't get cp strategy type, rc=-22` 与 `set work mode to bypass` 在 **5A 会话（dmesg_p4b1/p4b2）与 3A 会话（p4b3/p4b4）中都存在**（p4b4=32 次、p4b3=34、p4b2=44、p4b1=16）——**这是本机/本内核的既有状态，不是 3A DTBO 缺字段**；
- 日志里另有 `lcf_strategy_init error, not support low curr full`、`enable the adc failed rc=-524`、`buck-sm8350 no handler register` 等，均为既有无害告警（各会话均有）。

---

## 第 3 节：反汇编核实（`oplus_third_pps_target_voltage_check`，`raw/disas_third_pps_vtarget.txt`）

| 证据 | 地址 | 说明 |
| --- | --- | --- |
| 计数器 `curr_abnormal` | `0x0b6420: ldr w8,[x19,#0x918]` / `0x0b6430: str w9,[x19,#0x918]` | chip+0x918 计数 |
| 退出阈值 | `0x0b642c: sub wzr, w9, #0x4` + `0x0b6434: b.lt` | **count >= 4** 才触发 |
| 置 disable | `0x0b6440: ldr x0,[x19,#0xd8]` + 字符串 `"PPS_IBAT_ABNOR_VOTER"` | `pps_disable_votable`（chip+0xd8，BTF 已核） |
| ABNORMAL_CURR | `0x0b62ac: movz w8,#0xc8`（200）/ `0x0b62b4: movz w8,#0x12c`（300） | 阈值 200 或 300 mA（按条件二选一） |
| 判定 | `0x0b65b8: sub wzr, w21, w8` + `b.ge` → 正常 | `curr < ABNORMAL_CURR` 判异常 |

> 注：`curr` 由 `0x0b62dc: sub w21, wzr, w8`（对 gauge 电流取负）得到，日志里 `curr=-366/-350/-274/-213` 对应 ibat ≈ +213…+366 mA —— 均 < 200/300 门限。

---

## 第 4 节：根因结论

1. **适配器侧无瓶颈**：APDO pdo[4] 5–11 V / 5 A（55 W）、`final max_curr=5000`、`set PPS power=55000` 均已成立。
2. **请求侧无瓶颈**：`MAX_VOTER`/`BATT_TEMP_VOTER`/`STEP_VOTER` 均为 5000，`oplus_chg_set_pps_config` 已请求到 `7460mV-4500mA`。
3. **真正的瓶颈在 CP 与电流反馈**：
   - 电荷泵 `cp-sc8517` / `cp-adsp` 均被置为 **bypass**，且 `oplus_vc_strategy_alloc` 失败（**rc=-22，can't get cp strategy type**）→ `cp-virtual:1: no strategy`；
   - ADC 使能失败（`rc=-524`）→ 拿不到 Ibus，只能看 Ibat；
   - 电池实际电流只有 **0.2–0.4 A**（远低于请求的 4.5 A）；
   - 驱动自身 `oplus_third_pps_current_check` 判定 `curr < ABNORMAL_CURR(200/300 mA)`，连续 4 次后由 `PPS_IBAT_ABNOR_VOTER` 置 disable，`exit pps mode` → `STEP_VOTER` 归零 → 5 s 后 recovery 重试 → **循环**。
4. 该 CP 失败与 `oplus_pps_adapter=false`（第三方 PPS 路径）在 3A 与 5A 会话中**完全一致**，属既有行为；**不是**我们已改 25 项之外的 3A 隐藏字段问题。
5. 若要真正跑出 55W，需要让 CP 进入 2:1 工作模式（而不是 bypass）——这属于「电荷泵策略/适配器识别」层面，**不是 voter 或 DTBO 电流门限能解决的**；建议下一步先离线核查 `oplus_vc_strategy_alloc`（rc=-22）的调用条件与 `oplus,cp_ic / oplus,main_cp` DT 节点，再决定是否值得继续。

**Phase 4-B4 根因门禁**：本轮仅离线分析，未改源码、未重编、未碰手机；等你确认下一步方向。
