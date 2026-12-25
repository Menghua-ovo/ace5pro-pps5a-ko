# Phase 4 前置离线核查（CPA 编码 / puc 曲线映射与备份容量 / 最小修补与安全门禁草案）

- 结论：**`cpa_valid=0` 的根因已查实**——`oplus_cpa_probe` 把 `protocol_prio_table[i].power_mw` 存成 **DT 功率 × 1000（毫瓦）**，探针却按 `[1..200]` 校验，必然不通过；另 `power_mw` 只对部分协议写入，`max_power_mw` 才是全量。修正后 CPA 强指纹应改用 `max_power_mw` 并接受 mW 量纲。
- 备份容量：`puc_strategy` 全量 6 SOC × 6 温区槽位、单 SOC 约 24 行 → 全量约 **144 行**，`g_bak[64]` 不够，需扩到 **256**。
- 本轮 100% 离线：未执行 `adb`、未碰手机、未改内核树与两个业务仓库、未编写 Phase 4 代码。

---

## 第 1 节：`cpa_valid=0` 的精确编码（`oplus_cpa_probe` 0x5c760..0x5c890）

### 1.1 写入 `protocol_prio_table[i]` 的指令（`raw/disas_cpa_probe.txt`）

```
0x05c768: add  x27, x19, #0x32c            ; &cpa->protocol_prio_table[0]
0x05c794: add  x27, x27, #0x10             ; 每条 0x10 字节
0x05c7bc: bl   of_property_read_u32_index  ; 读偶数下标 -> 协议号
0x05c7c8: sub  wzr, w4, #0x6               ; if (protocol >= 6) skip
0x05c7cc: b.cc 0x5c800
0x05c800: str  w4, [x27, #0x0]             ; .protocol = 原始协议号（4/3/2/1/5，不是位掩码）
0x05c80c: ldr  w9, [x19, #0x328]           ; protocol_supported_type
0x05c824: str  w8, [x19, #0x328]           ; |= (1 << protocol)   ← 位图在这里
0x05c828: bl   of_property_read_u32_index  ; 读奇数下标 -> 功率（W）
0x05c834: movz w9, #0x3e8                  ; 1000
0x05c838: mul  w8, w8, w9                  ; power_mw = DT 值 * 1000  ← 毫瓦！
0x05c848: stp  w8, w8, [x27, #8]           ; max_power_mw (+0x8) = max_power_dynamic (+0xc) = power*1000
0x05c860: str  w8, [x27, #0x4]             ; power_mw (+0x4) 仅对 (1<<protocol)&0x23 的协议写入
```

**结论**：

| 字段 | 偏移 | 存什么 |
| --- | --- | --- |
| `protocol` | +0x00 | **原始协议号**（DT 里的 4/3/2/1/5），不是位掩码 |
| `power_mw` | +0x04 | DT 功率 **×1000（毫瓦）**，且只对部分协议写入（其余为 0） |
| `max_power_mw` | +0x08 | DT 功率 **×1000**，对所有 protocol∈[1..5] 写入 |
| `max_power_dynamic` | +0x0c | 同上 |
| `protocol_supported_type` | cpa+0x328 | 位图 `|= (1 << protocol)` |

### 1.2 本机 DT `[4,100, 3,100, 2,55, 1,18, 5,18]` 的实际表内容

| 槽位 | protocol | max_power_mw | power_mw |
| --- | --- | --- | --- |
| 0 | 4 (PD) | 100000 | 0 或 100000（取决于掩码） |
| 1 | 3 (UFCS) | 100000 | 同上 |
| 2 | **2 (PPS)** | **55000** | 55000 |
| 3 | 1 (VOOC) | 18000 | 同上 |
| 4 | 5 (PD_SVOOC) | 18000 | 同上 |

**为什么 `cpa_valid=0`**：探针原指纹要求 `power_mw ∈ [1..200]`，而实际值是 **mW（18000/55000/100000）**；且 `power_mw` 对部分协议为 0。`seen_cpa=123` 说明探针确实命中、路径安全，只是判定条件错。

### 1.3 修正后的 CPA 强指纹白名单

- `cpa = rd64(mms + 0x1e0)`，`kaddr_valid(cpa)`；
- `rd32(cpa + 0x328) != 0`（supported 位图非零）；
- 遍历 `cpa+0x32c` 起最多 6 条：`protocol ∈ [1..5]`，`max_power_mw ∈ [1000..200000]`（mW），且 `(supported >> protocol) & 1 == 1`；
- 遇到 `protocol == 0` 或越界即停止（空槽）；
- 采样 `{protocol, power_mw, max_power_mw}`，其中 `power_mw == 0` 视为"未设置"（记录原值即可，不参与判定）。

---

## 第 2 节：`puc_strategy` 6×6 曲线映射与备份容量

### 2.1 结构（BTF，已复核）

```
puc_strategy (0x2b8):
  +0x010  soc_curves[6]        每项 0x60  (puc_strategy_soc_curves)
           └ temp_curves[6]    每项 0x10  (puc_strategy_temp_curves: {rows ptr @+0x0, num @+0x8})
  rows: puc_strategy_data[20 字节]  {vbus @+0x0, vbat @+0x4, target_ibus @+0x8, flag @+0xc, time @+0x10}
```

`puc_strategy_alloc_by_node` 内可见 `add x24, x24, #0x10`（temp 槽步长）与 `add x24, x24, #0x60`（soc 段步长），与 BTF 一致。

### 2.2 DT 节点 ↔ 结构索引

| DT 节点（`pps_charge_third_strategy` 下） | 结构 |
| --- | --- |
| `strategy_soc_range_min` → `range_low` → `range_mid_low` → `range_mid` → `range_mid_high` → `range_high`（DtboTool `SEGS` 顺序） | `soc_curves[0..5]`（步长 0x60） |
| `strategy_temp_little_cool_high` / `strategy_temp_normal_low` / `strategy_temp_normal_high`（3 个属性） | 填入 `temp_curves[0..5]` 中的槽位（由驱动按温度区间展开，**不是** 1:1 对应 3 个槽位） |

**实机快照佐证**（Phase 3-C-2，soc 0）：`temp_curves[0..5]` 的 `num` = **2, 5, 7, 5, 0, 5**（5 个槽位有数据、1 个为空），首行 `target_ibus` 最大 5000 → 说明 3 个 DT 温区属性被展开到多个 temp 槽位；**修改时必须遍历全部 6×6 槽位并按 `num` 动态取行，不能只改 3 个槽**。

### 2.3 备份容量核算

- 单 SOC 行数（实机）= 2+5+7+5+0+5 = **24 行**；
- 6 个 SOC 段 → 约 **144 行**（若各 SOC 段结构相同；实现时按 `num` 动态累计，不假设）；
- 每行改 1 个 `u32`（`target_ibus`）→ 144 条备份；
- 另加：`high_current0..2` + `low_current2..0` = 6、`MAX_VOTER` = 1、CPA 表项 ≤ 5、`protocol_list` 可选 ≤ 5 → 合计约 **161 条**。

**结论**：`g_bak[64]` 不足，Phase 4 PoC 应扩为 **`g_bak[256]`**（并做上限检查：超限即 fail-closed 中止）。

---

## 第 3 节：Phase 4 受控写入 PoC 最小修补清单与安全门禁（草案，未写代码）

### 3.1 最小修补清单

| # | 目标 | 偏移/表达式 | 白名单（写前校验） | 新值 | 备注 |
| --- | --- | --- | --- | --- | --- |
| 1 | `MAX_VOTER` 槽位 | `votable + 0x020 + idx*0x18 + 4` | 原值 == 3000，idx ∈ [0..31]，`en==1` | 5000 | 仅在 `fp_ok` 后写 |
| 2 | `high_current0..2` | `limits + 0x8c/0x90/0x94` | 原值 ∈ {3000, 4000, 5000} | 5000/4000/3000 | **从 0x8c 起，严禁碰 +0x88** |
| 3 | `low_current2..0` | `limits + 0x98/0x9c/0xa0` | 原值 ∈ {4000, 5000} | 4000/5000/5000 | 同上 |
| 4 | `puc` 曲线 `target_ibus` | `soc_curves[si].temp_curves[ti].rows[r] + 8` | `rows` 合法、`num∈[1..64]`、原值 == 3000 | ≤ 5000（安全阶梯） | 6×6 全遍历，动态累计 |
| 5 | CPA `power_mw/max_power_mw` | `cpa+0x32c+i*0x10`（+4/+8） | `protocol∈[1..5]`、原值 ∈ {18000, 33000, 55000, 100000} | 55000（PPS） | 仅诊断/上报，可不写 |

### 3.2 `MAX_VOTER` 写入的锁与时机（关键）

- `cb_pre` 运行在 `oplus_pps_curr_vote_callback` 内，**此时 `vote()` 已持有 `vote_lock`（mutex）**；因此：
  - **不要在回调里再 `mutex_lock(vote_lock)`**（会自死锁，且 11 符号白名单也不允许 `mutex_lock`）；
  - 直接 `WRITE_ONCE(*(u32 *)(votable + 0x020 + idx*0x18 + 4), 5000)` 是**安全的**：`vote()` 的 `vote_lock` 已把其它 `vote()` 串行化，本模块自己的 `g_lock`（irqsave 自旋锁）只保护本模块快照，不与之嵌套；
  - 写入发生在 `vote()` 完成本次选举、调用回调之后 → 本次 `effective_result` 不变，**下一次任意 `PPS_CURR` 投票**（插拔/IC_VOTER）会按新值重选；无需（也无法）主动调用 `vote()`；
  - 更稳妥的做法：只在 `value != 5000` 且 `en == 1` 时写一次（幂等），并在 `stat` 里记录 `wrote_max` 计数。
- 备选：不在回调内写，而在 `rmmod`/下一次回调前写——但回调是唯一有 `votable` 指针的入口，故选择"回调内直接写"。

### 3.3 可逆备份 / 还原表

```c
struct bak_entry { u64 addr; u32 old; u8 valid; };
static struct bak_entry g_bak[256];   /* 上限 256，超出即 fail-closed */
```

- 写协议：读旧值 → 白名单校验 → 记录 `{addr, old}` → `WRITE_ONCE` → 回读校验；同一地址只备份一次（幂等）；
- 卸载：`unregister_kprobe` 后按备份**逆序**写回 `old`，逐条回读校验；
- 重启零残留：不写文件、不注册开机自启；
- `force_bad_fp=1`：指纹失败 → **零写入**（`stat` 增加 `writes=0` 断言）。

### 3.4 白名单红线（写前强制）

- `MAX_VOTER.value`：只允许 3000 → 5000，**绝不写 > 5000**；
- `high/low_current`：只允许 [1000..6000]，**绝不 > 6000**；
- `target_ibus`：只允许 3000 → ≤ 5000，**绝不 > 5000**；
- 永不触碰：`pps_ibat_over_*`、`pps_full_*_vbat`、温度门限、`batt_low_temp0 (+0x88)`、任何 `vbat/timeout` 字段；
- 任何指纹/白名单不符 → 立即中止并还原已写项。

**Phase 4 门禁**：本轮仅离线核查，未写任何写入版代码、未碰手机；等你审查拍板后再决定是否编写 `pps55w_rw_poc.c` 并切回 3A DTBO 实测。
