# Phase 4 全表核对：3A vs 5A DTBO `puc` 曲线与 PPS 属性（离线，只读）

- **结论（先看这条）**：**5A DTBO 的 `puc` 曲线表完整可核（156 行，6 SOC × 7 温区属性），PoC 的 11 条命中规则在其中命中 9 行，未发现 `si==5`、`vbat>4495` 或 `ibus!=3000` 中存在「5A 更高但当前 PoC 漏改」的条目**；`si==5` 行最高只有 2000 mA、`vbat==4500` 行最高只有 1666 mA，均低于 3000，**不构成漏改**。
- **数据边界（必须说清）**：本地只有 **5A DTBO 的逐行曲线**（`raw/dt_pps_props.json`，big-endian 20 字节/行）；**3A DTBO 的逐行曲线不在本地**（真机 stat 只留下汇总：137 行扫描、3/11 行命中、每 SOC 首行采样）。因此「3A vs 5A 逐行差异」**无法在离线条件下逐行给出**，本报告给的是：5A 逐行表 + 3A 汇总级差异 + 属性级差集。
- 全程 100% 离线：未执行 `adb`、未碰手机、未改源码与业务仓库。

---

## 第 1 节：5A DTBO `puc` 全表（`pps_charge_third_strategy`，156 行）

### 1.1 每 SOC × 温区属性行数（`raw/puc_table_audit.txt`）

| SOC 段 | 行数（little_cold / cool / little_cool / little_cool_high / normal_low / normal_high / warm） |
| --- | --- |
| si=0 `strategy_soc_range_min` | 2 / 5 / 7 / 5 / 5 / 5 / 2 |
| si=1 `strategy_soc_range_low` | 2 / 5 / 7 / 5 / 5 / 5 / 2 |
| si=2 `strategy_soc_range_mid_low` | 2 / 5 / 7 / 5 / 5 / 5 / 2 |
| si=3 `strategy_soc_range_mid` | 2 / 4 / 7 / 5 / 5 / 5 / 1 |
| si=4 `strategy_soc_range_mid_high` | 1 / 3 / 4 / 4 / 4 / 4 / 1 |
| si=5 `strategy_soc_range_high` | 1 / 1 / 1 / 3 / 3 / 3 / 1 |

合计 **156 行**（真机 stat 的 `rows=137` 是驱动 6 槽位视角，7 个 DT 温区属性中只有 6 个进 `temp_curves[0..5]`，少 19 行——与 156−137=19 吻合）。

### 1.2 PoC 规则会命中的行（`vbus==11000 && 3800<=vbat<=4495 && ibus==3000 && si<=4`）

| si | ti | row | vbus | vbat | ibus | PoC 目标 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 3 | 2 | 11000 | 4470 | 3000 | 5000 |
| 0 | 4 | 2 | 11000 | 4470 | 3000 | 5000 |
| 0 | 5 | 2 | 11000 | 4465 | 3000 | 5000 |
| 1 | 3 | 2 | 11000 | 4470 | 3000 | 5000 |
| 1 | 4 | 2 | 11000 | 4470 | 3000 | 5000 |
| 1 | 5 | 2 | 11000 | 4465 | 3000 | 5000 |
| 2 | 3 | 2 | 11000 | 4470 | 3000 | 5000 |
| 2 | 4 | 2 | 11000 | 4470 | 3000 | 5000 |
| 2 | 5 | 2 | 11000 | 4465 | 3000 | 5000 |

（5A 表命中 **9 行**；3A 真机 stat 的 `hit=11` 说明 3A 表里另有 2 行 4490 mV 档满足规则——与 Phase 4-B3 的 4480 阈值只命中 3 行、放宽到 4495 后命中 11 行一致。）

### 1.3 「是否有 5A 更高但被漏掉」核查（重点）

| 类别 | 5A 表实际值 | 是否漏改 |
| --- | --- | --- |
| `si==5`（range_high）行 | ibus 最高 **2000**（ti3/4/5 的 row0） | ❌ 不漏（PoC `si==5` 不改，5A 本身也只有 2000） |
| `vbat > 4495`（`vbat==4500`）行 | ibus 仅 1000/1166/1500/1666 | ❌ 不漏（CV 尾段本就低流） |
| `ibus != 3000` 且 `ibus>3000` 的行 | si0–2：5000 / 4000；si3：4500 / 3500；si4：3500 | ❌ 不算漏（这些**已经是 5A 的目标值**，PoC 不动是对的） |
| `ibus == 3500` 且目标更高（si==4 目标 4000） | si4 ti3/4/5 row0 = 3500 | ⚠️ **V3.1 可评估项**：PoC 只改 `==3000`，不会把 3500 抬到 4000（差 500 mA，但 3A 表是否有 3500 行未知） |

**`ibus` 全表分布**：1500×34、1000×27、1300×14、2000×12、2500×10、5000×9、4000×9、3000×9、1666×9、2100×7、3500×6、2700×4、4500×3、1166×3。
**`vbat` 全表分布**：4470×42、4150×26、4500×24、4465×21、4330×14、4490×10、4475×6、4130×6、4140×4、4120×3。

---

## 第 2 节：3A vs 5A 属性级差集（PPS + CPA）

| 属性 / 字段 | 3A 实测 | 5A 实测 | 当前 PoC 覆盖 |
| --- | --- | --- | --- |
| `oplus,curr_max_ma`（cfg+0x8） | 3000 | 5000 | ✅ 项 1b（3000→5000） |
| `oplus,pps_strategy_normal_current`（limits+0x70） | 3000 | 5000 | ✅ 项 2b（默认 3A 必改） |
| `oplus,pps_over_high_or_low_current`（limits+0xb4） | 3000 | 5000 | ✅ 项 4（`patch_over_limits=1`） |
| `oplus,pps_strategy_high_current`（limits+0x8c/0x90/0x94） | 3000/3000/2000 | 5000/4000/3000 | ✅ 项 2 |
| `low_current2..0`（limits+0x98/0x9c/0xa0） | 3000/3000/3000 | 4000/5000/5000 | ✅ 项 2 |
| `oplus,pps_ibat_over_oplus/third`（limits+0xe4/0xe0） | 4400/4400 | 6400/6400 | ✅ 项 4（`patch_over_limits=1`） |
| `MAX_VOTER`（votable+0x020+idx*0x18+4） | 3000 | 5000 | ✅ 项 1 |
| CPA `oplus,protocol_list` PPS 槽（protocol 2） | 33000 | 55000 | ✅ 项 5（`patch_cpa=1`） |
| `oplus,pps_full_normal_hw_vbat` | 4540 | 4540 | ⛔ 永不触碰（安全红线） |
| `oplus,pps_full_warm_vbat` | 4130 | 4130 | ⛔ 永不触碰 |
| `oplus,pps_timeout_oplus` | 14888 | 14888 | ⛔ 永不触碰 |
| `oplus,pps_strategy_batt_high_temp` / 温区门限 | 相同 | 相同 | ⛔ 永不触碰 |
| `puc` 曲线行 | 137 行（6 槽）/命中 11 | 156 行（7 属性）/规则命中 9 | ✅ 项 3（`vbat<=4495`、`ibus==3000`、`si<=4`） |
| `LIMIT_FCL_VOTER`（gauge FCL） | 4250（3A 实测） | 同策略（5A 共用） | ⛔ 永不触碰（Phase 4-B5 FCL 终审） |

**5A DT 里 PPS 节点共 37 个属性**（`compatible`、`oplus,cp_ic`、`oplus,curr_max_ma`、`oplus,curve_strategy_name`、`oplus,dpdm_switch_ic`、`oplus,plc_strategy-data/-names`、`oplus,pps_charge_strategy_soc/temp`、`oplus,pps_current_change_timeout`、`oplus,pps_full_*`、`oplus,pps_ibat_over_*`、`oplus,pps_ic`、`oplus,pps_little_cool_high_temp`、`oplus,pps_low_temp`、`oplus,pps_over_high_or_low_current`、`oplus,pps_strategy_batt_high_temp`、`oplus,pps_strategy_high_current`、`oplus,pps_strategy_normal_current`、`oplus,pps_timeout_*`、`oplus,pps_warm_allow_soc/vol`、`oplus,soc_range`、`oplus,target_vbus_mv`、`oplus,temp_range`、`oplus,temp_type`、`phandle`、`name`）；CPA 节点仅 2 个：`oplus,default_protocol_list`（16 B）、`oplus,protocol_list`（40 B = `[4,100,3,100,2,55,1,18,5,18]`）。

---

## 第 3 节：最终覆盖率表

| 分类 | 条目 | 数量 |
| --- | --- | --- |
| **已覆盖（PoC 25 项）** | `MAX_VOTER`、`cfg_cur`、`high/low` 6、`normal`、`over`、`ibat×2`、`puc` 行 11、CPA 2 | **25** |
| **刻意不碰（安全红线）** | `hw_vbat`、`warm_vbat`、`full_*_vbat`、温区门限、`timeout`、`batt_low_temp0(+0x88)`、`LIMIT_FCL_VOTER` | 全部 |
| **待 V3.1 评估** | ① `si==4` 的 3500 行是否抬到 4000（差 500 mA，需先确认 3A 表是否有 3500）；② 是否把「只改 `==3000`」放宽为「`< seg` 则抬升」（会多改 3500/4000 行，风险更高）；③ 是否需要采集 **3A 逐行曲线**以做真正的逐行 diff | 3 项 |

**下一步（如需真正的 3A↔5A 逐行 diff）**：在 3A DTBO 下用 `pps55w_ro_full` 的只读 stat 采集 `soc_curves[0..5].temp_curves[0..5]` 全 6×6 行（约 137 行）落盘后，与本报告的 5A 表做逐行对比；本轮因无 3A 逐行数据，未做该对比。

**Phase 4 全表核对门禁**：本轮仅离线分析，未改源码、未重编、未碰手机。
