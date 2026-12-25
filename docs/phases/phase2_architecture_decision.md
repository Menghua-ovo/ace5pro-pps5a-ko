# Phase 2 技术路径决策与防偏移架构设计：一加 Ace 5 Pro 55W PPS 免改 DTBO 预研

- 结论先行：**Go（有条件）** —— 采用**路径 2：运行时 kprobe 独立 `.ko` 原地修补**；路径 1（早期 KPM / DT 修补）当前环境**不可行**。
- 操作属性：纯离线架构评审；未执行 `adb`、未编译、未写任何 `.c`/`.ko`/KPM 代码、未修改两个仓库（仅只读查阅 `DTBO工具箱（Ace5Pro）` 的补丁定义）。
- 证据来源：Phase 0/1 采集件 + 本次补查（`scripts/` 复用 `elfutil.py`、`btf.py`、`xref_fast.py`，0.3s 级扫描）。

---

## 第 1 节：Step 0 补查原始证据摘要

### 1.1 `struct votable` 布局与 `MAX_VOTER` 运行期提额可行性

**BTF 实测（`scripts/btf_dump.py votable client_vote`）**

| 结构体 | 大小 | 字段（偏移） |
| --- | --- | --- |
| `struct votable` | 0x680 | `+0x000 name`、`+0x010 data/type`、`+0x020 votes[32]`（`struct client_vote`，步长 0x18）、`+0x320 num_votes`、`+0x324 type`、`+0x328 effective_client_id`、`+0x32c effective_result`、`+0x330 override_result`、`+0x338 vote_lock`（mutex）、`+0x368 data`、`+0x370 callback`、`+0x378 status callback`、`+0x380 client_strs[32]`（`char *`，32×8=0x100）、`+0x480 voted_on`、`+0x498 force_val`（u32）、`+0x4a8 force_active`（bool） |
| `struct client_vote` | 0x18 | `+0x000 enabled`（bool）、`+0x004 value`（int）、`+0x008 check_func`（函数指针）、`+0x010 关联项` |

**关键函数反汇编证据**

`get_effective_result_locked`（0x6a28，52 字节）：

```
0x006a2c: ldr w9, [x0, #0x4a8]      ; force_active
0x006a34: cbz w9, 0x6a48
0x006a38: ldr w0, [x8, #0x498]      ; force_active -> 直接返回 force_val
0x006a3c: ret
0x006a48: ldr w0, [x8, #0x330]      ; override_result
0x006a4c: add wzr, w0, #0x16        ; == -EINVAL ?
0x006a54: ldr w0, [x8, #0x32c]      ; 是 -> effective_result
```

`vote`（0x6bcc，2240 字节）：

```
0x006c10: add  x19, x0, #0x338      ; &vote_lock
0x006c28: bl   mutex_lock
0x006c2c: ldr  w26, [x20, #0x320]   ; num_votes
0x006c68: bl   strcmp               ; 按 client_strs[i] 匹配投票者名
0x006f28: bl   vote_min             ; type=0 -> VOTE_MIN
0x006f44: bl   vote_set_any
0x006f5c: bl   vote_max
0x006f6c: ldr  w8, [x20, #0x32c]    ; 旧 effective_result
0x006f8c: str  w6, [x20, #0x328]    ; effective_client_id
0x006fc4: str  w22, [x20, #0x32c]   ; effective_result = 新值
0x006fe4: ldr  x8, [x20, #0x370]    ; callback
0x006fec: ldr  w9, [x20, #0x4a8]    ; force_active
0x006ff0: cbnz w9, 0x744c           ; force_active=1 -> 跳过回调
0x006ff4: ldr  w9, [x20, #0x330]    ; override_result
0x006ff8: add  wzr, w9, #0x16
0x006ffc: b.ne 0x744c               ; override 生效 -> 跳过回调
0x007000: ldr  x1, [x20, #0x368]    ; callback(votable, data=chip, effective, en, name)
```

`votable_force_active_write`（0x976c，456 字节）：

```
0x00984c: add  x21, x20, #0x338     ; &vote_lock
0x009854: bl   mutex_lock
0x00986c: str  w10, [x20, #0x4a8]   ; force_active = 写入值
0x009874: cbz  w9, 0x988c
0x009878: ldr  x1, [x20, #0x368]    ; data = chip
0x00987c: ldr  w2, [x20, #0x498]    ; force_val
0x009880: adrp x3, "DEBUG_FORCE_CLIENT"
0x0098d0: mov  x0, x20
0x0098f0: blr  x8                  ; callback(votable, chip, force_val, 1, "DEBUG_FORCE_CLIENT")
0x0098fc: bl   mutex_unlock
```

**结论（a）**：**可以**在 `struct votable` 内按强指纹定位 `MAX_VOTER` 槽位——`client_strs[i]`（votable+0x380，i < num_votes）用受限长度字符串比较找到 `"MAX_VOTER"`，再取 `votes[i]`（votable+0x020 + i*0x18），校验 `enabled==1` 且 `value ∈ {3000, 5000}`，然后**在 `vote_lock`（votable+0x338）保护下**把 `value` 原地改为 5000。`vote()` 每次都会用 `votes[]` 重新选举（`vote_min/max/set_any`）并更新 `effective_result`，因此**不需要额外触发重选**：下一次任何 `PPS_CURR` 投票（插拔时 `oplus_pps_set_ic_pps_curr_vote` 的 `IC_VOTER`、或其它 13 处投票点之一）就会按新值重算并回调 `oplus_pps_curr_vote_callback`。并发安全由同一把 `vote_lock` 保证；**不要**在未持锁时写 `votes[]`。

**结论（b）**：`force_val` + `force_active=1` 时，`get_effective_result_locked` 直接返回 `force_val`，且 `vote()` 跳过回调——即**完全绕过 `MAX_VOTER` 与所有其它 voter**。本 KO 中**不存在 `CURVE_VOTER`**（字符串 xref = 0；曲线不是 votable，见 1.2）。写入 `force_val` 后再写 `force_active=1` 会立即以 `"DEBUG_FORCE_CLIENT"` 身份回调，把 `chip->target_curr_ma` 设为 `force_val`。注意：这会同时绕过 `IC_VOTER`（CP `iin_max` 安全上限），因此只建议在「配合 `cvchg` 接管」场景使用（与 `COMPAT.md` 的「接管：写 force_val + 温控压流」一致），纯原厂模式应改 `MAX_VOTER` 槽位以保留 min() 语义。

### 1.2 `limits` 运行期消费点与 `pps_charge_third_strategy` 曲线结构

**运行期直接读取（`raw/pps_field_access.txt`，扫描全部 `oplus_pps_*` 函数）**

| 字段 | chip 偏移 | 运行期读取者 | 证据 |
| --- | --- | --- | --- |
| `limits.pps_strategy_high_current1` | +0x9c8 | `oplus_pps_monitor_work` | 0x0b08dc / 0x0b0b2c / 0x0b0c9c / 0x0b0e38 / 0x0b0e98 / 0x0b13b8 / 0x0b2044 / 0x0b236c / 0x0b2a44 / 0x0b2af8 |
| `limits.pps_strategy_high_current2` | +0x9cc | `oplus_pps_monitor_work` | 0x0b02f0 / 0x0b0580 / 0x0b15d4 / 0x0b19b4 |
| `limits.pps_strategy_low_current0` | +0x9d8 | `oplus_pps_monitor_work`（写回） | 0x0b2378 / 0x0b2b10 |
| `limits.pps_strategy_low_current1` | +0x9d4 | `oplus_pps_monitor_work` | 0x0b0bb0 / 0x0b2440 |
| `limits.pps_full_normal_hw_vbat` | +0x9fc | `oplus_pps_monitor_work` | 0x0b0830 |
| `limits.pps_full_cool_sw_vbat_third` | +0xa04 | `oplus_pps_monitor_work` | 0x0b044c |
| `limits.pps_full_normal_hw_vbat_third` | +0xa0c | `oplus_pps_monitor_work` | 0x0b0248 / 0x0b0524 / 0x0b0548 / 0x0b0644 / 0x0b0704 |
| `config.target_vbus_mv` | +0x888 | `oplus_pps_get_adapter_power_mw`、`oplus_pps_monitor_work`（索引） | 0x0ac024、0x0b13bc |
| `config.curr_max_ma` | +0x890 | 仅 `oplus_pps_probe`（投票 `MAX_VOTER`） | 0x0ad568 |

**未被直接读取的字段（重要）**：`pps_strategy_normal_current`（+0x9a8）、`pps_over_high_or_low_current`（+0x9ec）、`pps_ibat_over_third`（+0xa18）、`pps_ibat_over_oplus`（+0xa1c）——按偏移扫描全部 6,781 个函数、并扫描所有 `add x?, x?, #0x938`（构造 `limits` 指针）均**没有任何读者**；probe 只写不读。`oplus_pps_check_ibat_safety`（内联在 `oplus_pps_monitor_work`，字符串 0x0b130c）读取的是 `chip+0x9c8`（`high_current1`）与 `chip+0x888/0x88c` 派生值，而不是 `0xa1c`。**含义**：这 4 个 DT 字段在本版本 KO 中属于「写入但不消费」；改它们不会改变运行期行为（安全但可能无效果）。Phase 3 需用只读 kprobe 在 `oplus_pps_monitor_work` 处抓取 `chip` 并核对实际比较寄存器，确认是否存在间接消费路径。

**`pps_charge_third_strategy` 结构（`chip+0x7f0`）**

- 反汇编：`0x0ad720` `adrp x1,"pps_charge_third_strategy"` → `of_get_child_by_name` → `0x0ad734` 取 `chip+0x898`（`config.curve_strategy_name`）→ `oplus_chg_strategy_alloc_by_node` → `0x0ad744` **`str x0,[x19,#0x7f0]`**。
- BTF：`oplus_chg_strategy`（0x10）= `{ desc; bool }`；PPS 侧具体实现为 `struct puc_strategy`（0x2b8）：`+0x010 soc_curves[6]`（每项 `puc_strategy_soc_curves` 0x60 = `temp_curves[6]`，每项 `puc_strategy_temp_curves` 0x10）、`+0x250 soc_range_data`、`+0x26c temp_range_data[7]`、`+0x298 curr_level`、`+0x2a8 over_time`、`+0x2b0 ctd_strategy`。
- 曲线行 = 5 个 u32（Phase 0 解码：`{vbus_mv, vbat_mv, target_ibus_ma, flag, 0}`，如 `[11000, 4110, 9100, 0, 0]`）。
- 运行期求值：`oplus_pps_get_curve_ibus`（0xab958）取 `chip+0x7f8` 的 strategy → `oplus_chg_strategy_get_data` → 返回 `puc_strategy_ret_data`（`+0x008 target_ibus`，0xab9ac 从 `[sp+0x10]` 取出）；另用 `chip+0x808`（`ccd_strategy`）以 `"curve_ibus"` 作 process data 再取一次。`oplus_chg_strategy_get_data`（0x1c6290）按 desc 分发到 `puc_strategy_get_data`（0x1c88c8）。
- **3A 上限的位置**：原厂 3A 时第三方曲线的每一行 `target_ibus` 最大 3000；该值在 probe 时由 `oplus_chg_strategy_alloc_by_node` 解析 DT 后**拷贝进堆上的 `puc_strategy.soc_curves`**，运行期从堆读取，DT 内存不再被访问。因此运行期原地抬升有两条路：① 按指纹定位 `chip+0x7f0` → `puc_strategy` → `soc_curves[6].temp_curves[6]` 的堆数组，逐行把 `target_ibus` 抬到目标阶梯；② 对 `puc_strategy_get_data` 做 kretprobe，在返回前修改 `ret_data->target_ibus`（不改函数指针，kCFI 安全，但需注意与 `last_gear` 一致性）。**不能**通过 `puc_strategy_get_data` 的入参放行——它没有上限参数，只有出参。

### 1.3 3A→5A 全量差量对照（只读查阅 `DTBO工具箱（Ace5Pro）/app/src/.../DtboTool.java`）

工具实际修改的 PPS 相关属性全集（`DtboTool.java` 第 407–474 行）：

| # | 节点/属性 | 3A（原厂）→ 5A（工具写入） | Phase 1 最小集合是否覆盖 |
| --- | --- | --- | --- |
| 1 | `oplus,cpa/oplus,protocol_list` 中协议 2 的功率 | 33 → **55** | 否（Phase 1 判为「可选」） |
| 2 | `oplus,pps_charge/oplus,curr_max_ma` | 3000 → **5000** | 是 |
| 3 | `oplus,pps_charge/oplus,pps_strategy_normal_current` | （由工具写入值推断）3000 → **5000** | 是 |
| 4 | `oplus,pps_charge/oplus,pps_over_high_or_low_current` | 原值未记录 → **5000** | 是 |
| 5 | `oplus,pps_charge/oplus,pps_ibat_over_third` | 4400 → **6400** | 是 |
| 6 | `oplus,pps_charge/oplus,pps_ibat_over_oplus` | 4400 → **6400** | 是 |
| 7 | `oplus,pps_charge/oplus,pps_strategy_high_current`（6 项） | 原值未记录 → **[5000,4000,3000,5000,5000,4000]** | 是 |
| 8 | `oplus,pps_charge/pps_charge_third_strategy/strategy_soc_{range_min..range_high}/strategy_temp_{normal_low,normal_high,little_cool_high}`（6×3 张表） | 逐行重写为 5000/4000/3000/2000 等阶梯 | **否（Phase 1 遗漏）** |
| 9 | `oplus,pps_charge/pps_charge_oplus_strategy` | 工具**不修改**（仅第三方路径） | — |

**结论**：Phase 1 的「最小集合」漏了第 8 项（第三方曲线表）与第 1 项（`protocol_list` 的 33→55）。第 8 项是**非 OPLUS 适配器走 PPS 时的实际电流阶梯来源**，在纯原厂模式下必须同步修改，否则即使 `MAX_VOTER=5000`，曲线表仍会把请求限制在 3000。第 1 项只影响 CPA 的功率上报/预算（Phase 1 已证），不改不影响电流，但为了「协议声明 55W」与实测一致，建议同步。

**CPA 侧 kprobe 方案**：`oplus_cpa_protocol_get_power`（0x5b720）第一个参数 `x0 = struct oplus_cpa *`；`protocol_prio_table` 在 `+0x32c`，每项 0x10 字节（`protocol` @+0, `power_mw` @+4，`max_power_mw` @+8，`max_power_dynamic` @+0xc）。kprobe 捕获 `x0` 后按指纹（`+0x328 protocol_supported_type` 非零、表内协议号 ∈ {1,2,3,4,5}、功率 ∈ {18,33,55,100} 等）校验，即可定位 PPS 项并原地把 `power_mw` 33→55（`max_power_mw` 是否同步需 Phase 3 抓值确认）。

---

## 第 2 节：两条候选路径量化对比

| 维度 | 路径 1：早期 KPM / 内存 DT 修补 | 路径 2：运行时 kprobe `.ko` 原地修补 |
| --- | --- | --- |
| 当前环境可行性 | **不可行**：`ksud kpm list` 返回 `os error 95`（EOPNOTSUPP，Phase 0）；`/data/adb/kpm` 为空；无 KernelPatch 符号；`CONFIG_OF_DYNAMIC` 未启用（Phase 0 config） | **可行**：kprobe 按名注册，`CONFIG_KPROBES=y`、`CONFIG_KALLSYMS_ALL=y` |
| 是否需要换内核/Root 方案 | 需要（换支持 KPM 的内核或换 Root 方案） | 不需要 |
| 生效时机 | probe 之前，驱动按新参数完整初始化（最干净） | probe 之后；需重插拔触发重选举/重算 |
| 偏移漂移风险 | 无（改的是 DT 属性名） | 有；靠 ≥4 字段强指纹 + 失败即中止 |
| kCFI 风险 | 无 | 无（只改数据，不改函数指针） |
| 实现成本 | 高（需先解决 KPM 内核支持，且 `OF_DYNAMIC` 未开需另想内存 DT 修改途径） | 中（kprobe + 指纹 + 可逆备份） |
| OTA 稳定性 | 取决于 DT 属性名是否变化 | 取决于结构体布局；指纹可检测漂移 |
| 结论 | **No-Go（当前环境）** | **Go（有条件）** |

**路径 1 的细节**：即使未来获得 KPM 支持，`CONFIG_OF_DYNAMIC` 未启用意味着不能通过 `of_update_property` 改 DT；只能在内核解压/unflatten 阶段做内存补丁，或直接改 `__dtb` 镜像——两者都依赖未导出的内核内部符号，且需要 kallsyms 地址（`kptr_restrict=2` 已隐藏），风险与维护成本高于路径 2。建议在 Phase 2 明确**不选路径 1**，待未来内核支持 KPM 且开放 `OF_DYNAMIC` 时再评估。

---

## 第 3 节：强制 Go / No-Go 4 项硬门槛逐条裁决

| # | 硬门槛 | 证据 | 裁决 |
| --- | --- | --- | --- |
| 1 | 关键门限不受安全固件/TZ 锁定，或可在运行期安全覆写 | Phase 1 证明：DT 门限仅存驱动私有结构体，probe 无 ADSP/硬件写；`curr_max_ma` 只被 `vote(PPS_CURR, MAX_VOTER)` 消费；`oplus_chg_set_pps_config` 只发请求值 | **通过** |
| 2 | 全程零 kCFI 函数指针篡改风险 | 本方案只写数据（`votes[].value`、`limits.*`、`protocol_prio_table[].power_mw`、可选曲线堆数组），不注册/替换任何函数指针；kprobe 仅挂 pre_handler（内核已有机制） | **通过** |
| 3 | 具备 OTA 防偏移强指纹机制（不匹配即 fail-closed） | 第 4 节给出 ≥4 字段白名单指纹（`target_vbus_mv=11000`、`curr_max_ma∈{3000,5000}`、`pps_full_warm_vbat=4130`、`pps_full_normal_hw_vbat=4540`、`pps_timeout_oplus=14888`、`pps_ibat_over_oplus∈{4400,6400}`）；任一不符即中止且不写入 | **通过** |
| 4 | 卸载可 100% 恢复全部已改原值且重启零残留 | 第 5 节：每次写入前备份原值到静态数组，卸载按逆序还原并校验；不写任何持久化文件，重启零残留 | **通过** |

**裁决：4/4 通过 → Go（有条件）**。条件：① Phase 3 只读探针须在**原厂 3A DTBO** 上复测并确认指纹值域（当前设备是 5A DTBO，需先还原 3A 再采基线）；② 符号预算需在 Phase 3 编译时以 GKI 6.6 `Module.symvers` 校验（见第 6 节）；③ 若 Phase 3 发现 `limits` 字段存在未识别的间接消费路径，须回退到「同时修补 `limits` + `MAX_VOTER` + 曲线表」的超集方案。

---

## 第 4 节：最终选型与防偏移强指纹算法设计

### 4.1 选型

**路径 2：独立 `.ko` + kprobe 入口捕获实例 + 强指纹定位 + 原地数据修补**。入口优先级：

1. `oplus_pps_curr_vote_callback`（0xb70c0）：`x0=votable`、**`x1=chip`**、`w2=effective`——唯一且稳定，首选。
2. `oplus_pps_pdo_set`（0xb5360）：`x0=chip`——每次下发 PDO 前触发。
3. `oplus_mms_get_drvdata`（PPS topic）——需先拿 topic 指针，作为兜底。
4. `oplus_cpa_protocol_get_power`（0x5b720）：`x0=cpa`——CPA 侧入口。

### 4.2 零硬编码偏移的定位流程

**Step A：拿 chip**（kprobe pre_handler，只读寄存器，不睡眠、不分配内存）
- 从 `oplus_pps_curr_vote_callback` 的 `x1` 取 `chip`。
- 立即校验：`*(u32*)(chip+0x0d0) == votable`（`x0`），且 `*(u32*)(chip+0x0d0)` 非空；`chip+0x0d0` 是 `pps_curr_votable`，这是**第一重锚点**（该字段与入口参数天然一致，不受布局漂移影响——若漂移则不等，直接失败）。
- 可选：`chip+0x888` 处 `target_vbus_mv==11000`。

**Step B：小窗口扫描定位 `config`**
- 在 `chip+0x800 .. chip+0x1000` 范围按 4 字节对齐扫描，找 `u32 == 11000` 且其后 4 字节 `∈ {3000, 5000}` 的位置 → 记为 `cfg_off`（当前 0x888）。
- 校验 `cfg_off + 0x10`（`curve_strategy_name`）为内核指针（`>= 0xffff000000000000` 且 8 字节对齐），`cfg_off + 0x18/0x1c`（`curr_max_ma_percent_75/85`）在 (0, 100] 区间。
- `limits_off = cfg_off + 0xb0`（当前 0x938）。

**Step C：`limits` 强指纹（≥4 字段，全部白名单）**
| 偏移（相对 limits） | 字段 | 白名单 |
| --- | --- | --- |
| +0x00（cfg+0xb0） | `pps_strategy_temp_num` | 5..8 |
| +0x70 | `pps_strategy_normal_current` | {3000, 5000} |
| +0x8c/+0x90/+0x94 | `pps_strategy_high_current0/1/2` | {2000..5000} |
| +0xb4 | `pps_over_high_or_low_current` | {3000, 4400, 5000} |
| +0xc4 | `pps_full_normal_hw_vbat` | 4500..4560 |
| +0xc8 | `pps_full_warm_vbat` | 4100..4150 |
| +0xdc | `pps_timeout_oplus` | 14000..16000 |
| +0xe4 | `pps_ibat_over_oplus` | {4400, 6400} |

**判定**：上述至少 4 项命中且无冲突才继续；否则 `restore_all()` 后返回 `-EINVAL`（fail-closed，零写入）。

**Step D：定位 `MAX_VOTER` 槽位**
- `num = *(u32*)(votable+0x320)`，要求 1 ≤ num ≤ 32。
- 遍历 `i in [0, num)`：`name = *(char**)(votable+0x380 + i*8)`；用 `strncmp(name, "MAX_VOTER", 16)`（内核地址安全读，限制长度）匹配。
- 命中 `i` 后：`vote = votable+0x020+i*0x18`；校验 `*(u8*)vote == 1`、`*(s32*)(vote+4) ∈ {3000, 5000}`。
- 备份 `{votable+0x020+i*0x18+4, old}`；在 `mutex_lock(votable+0x338)` 下写 5000，`mutex_unlock`；回读校验。

**Step E：`protocol_list` 定位（可选，用于功率上报）**
- kprobe `oplus_cpa_protocol_get_power` 取 `cpa`；校验 `*(u32*)(cpa+0x328)` 非零且表项协议号 ∈ {1,2,3,4,5}、功率 ∈ {18,33,55,100}。
- 找 `protocol==2` 的项，备份并写 `power_mw=55`（`max_power_mw` 是否同步待 Phase 3 抓值）。

**负向自测设计**：① 故意把 `cfg_off` 候选位置偏移 ±4 再校验，应全部失败；② 传入伪造 `votable`（`num_votes=0` 或 `client_strs` 越界）应中止；③ 在 5A 与 3A 两种 DTBO 上分别验证白名单（`curr_max_ma` 3000/5000、`ibat_over` 4400/6400）。

### 4.3 最小修补集

**纯原厂模式（不依赖 `cvchg`，仅靠本模块解锁 55W）**
1. `votes[MAX_VOTER].value` 3000 → **5000**（在 `vote_lock` 下；下次投票生效）。
2. `limits.pps_strategy_high_current0/1/2` 与 `low_current0/1/2` → 与 5A DTBO 一致 `[5000,4000,3000,5000,5000,4000]`。
3. `limits.pps_strategy_normal_current` 3000 → 5000（当前版本未发现读者，但为一致性保留）。
4. `limits.pps_over_high_or_low_current` → 5000、`limits.pps_ibat_over_oplus/third` → 6400（同上，写但不一定被读）。
5. **第三方曲线堆数组**：按 `chip+0x7f0` → `puc_strategy` → `soc_curves[6].temp_curves[6]` 定位，把每行 `target_ibus` 抬到与 5A DTBO 一致的阶梯（至少保证 SOC 0–75% 档 ≥5000、75–85% ≥4000、85%+ ≥3000；具体行值按 `DtboTool.presetRows` 的 aggressive 预设）。
6. `cpa->protocol_prio_table[PPS].power_mw` 33 → 55（仅上报/预算，可选）。

**配合 `cvchg` 接管模式（cvchg 已写 `force_val` + `force_active`）**
- **不需要**改 `MAX_VOTER`（`force_active` 直接生效）。
- 必需：`limits` 中 `over_high_or_low_current`、`ibat_over_oplus/third`、`strategy_high/low_current`（供 cvchg 的温控压流读取），以及第三方曲线堆数组（若 cvchg 不改曲线）。
- 可选：`protocol_prio_table`。
- 注意：`force_active=1` 会绕过 `IC_VOTER`，此时 `IC_VOTER` 的 CP 安全上限失效——这是 `cvchg` 既有行为，本模块不重复引入。

---

## 第 5 节：100% 可逆备份/还原与并发安全设计

**备份结构（静态数组，不分配内存）**

```c
struct bak_entry { void *addr; u32 old; u8 size; u8 valid; };
static struct bak_entry g_bak[64];   /* 上限 64 条，超出即中止 */
```

**写入协议（每次写入前）**
1. 读当前值 `cur`；若 `cur == new` 且已有备份 → 直接跳过（幂等，不覆盖原值）；若 `cur == new` 且无备份 → 记录 `old = cur` 后仍视为已改（便于卸载还原）。
2. 若 `cur` 不等于白名单允许值（如 `MAX_VOTER.value` 不在 {3000,5000}）→ fail-closed 中止，不写。
3. 写入：`WRITE_ONCE(*(u32*)addr, new)`（对齐 u32，AArch64 单拷贝原子）；`smp_wmb()` 后回读校验 `== new`。
4. 记录 `{addr, old}`。

**并发安全**
- `votes[]` 必须在 `mutex_lock(votable+0x338)` 内修改（与 `vote()` 同一把锁）。
- `limits.*` 在 `oplus_pps_monitor_work` 中被无锁读取；由于只做「抬升」且字段为对齐 u32，单次写入原子，最坏情况是某一轮状态机读到新旧混合值（不会造成安全回退，只会短暂使用旧上限）。若要求更强一致性，可在 `oplus_pps_monitor_work` 的 kprobe 入口短暂 `mutex_lock(chip+0x6e8)`（`cmd_data_lock`）——但需确认 monitor_work 不持有该锁，Phase 3 验证后再定。
- 不在 kprobe handler 内睡眠（`vote()` 的 kprobe 只读寄存器）；实际写操作放在 workqueue/定时器上下文（进程上下文，可睡眠）。

**还原顺序与卸载**
- 卸载：先 `unregister_kprobe`，再按备份数组**逆序**写回 `old`，逐条回读校验；任一条失败则记录并保留（不静默）。
- 防重复写入：`g_applied` 标志；`module_exit` 中 `restore_all()` 后清零。
- 重启零残留：不写文件、不注册 reboot notifier、不设开机自启；`oplus_pps_probe` 每次开机都会重新按 DT 初始化，模块不随系统启动（Phase 3 不安装为模块，只手动 `insmod` 测试）。

---

## 第 6 节：GKI 6.6 符号预算与编译路径确认

**Phase 3 `.ko` 预计需要的外部符号**

| 符号 | 用途 | GKI 6.6 是否导出（待编译校验） |
| --- | --- | --- |
| `register_kprobe` / `unregister_kprobe` | 挂 `oplus_pps_curr_vote_callback`、`oplus_pps_pdo_set`、`oplus_cpa_protocol_get_power` | 是（kprobes 子系统） |
| `register_kretprobe` / `unregister_kretprobe` | 可选：`puc_strategy_get_data` 出参修正 | 是 |
| `mutex_lock` / `mutex_unlock` | 保护 `votes[]`（`vote_lock`） | 是 |
| `printk` / `_printk` | 日志 | 是 |
| `kmalloc` / `kfree`（可选） | 若不用静态数组 | 是 |

**零新增结论**：本方案不调用 `kallsyms_lookup_name`（GKI 未导出）、不调用任何 OPLUS 私有符号（`vote`、`puc_strategy_get_data` 等均通过 kprobe 按名挂接，不直接调用），预计外部符号 ≤ 8 个，全部为 GKI 通用导出符号。与 `cvchg.c` 的 11 符号红线对照：**本工作区没有 `cvchg.c` 源码（不在预研目录，且本阶段禁止碰手机/仓库），无法逐符号比对**；从功能推断 `cvchg` 同样使用 `register_kprobe`/`mutex_lock`/`printk` 等，本方案不引入新类别（无 `kallsyms_lookup_name`、无 `filp_open`、无 `copy_from_user`）。Phase 3 编译时须以 `Module.symvers` 输出实际 import 列表并做差集。

**编译路径**：WSL Ubuntu-22.04 + 自备 GKI 6.6 头文件（`include/generated/autoconf.h`、`Module.symvers`），`make -C <kernel> M=<module> modules`；不得在本机安装额外软件包。若缺少 GKI 头文件，则 Phase 3 只能做到「只读探针脚本 + 现有 KO 静态验证」，需先确认工具链可用性。

---

## 第 7 节：Phase 3 只读探针 PoC 验收契约与风险登记

**验收契约（Phase 3 必须 100% 只读）**
1. **严禁**任何目标内存写指令：不写 `chip`、不写 `votable`、不写 `cpa`、不写 `protocol_prio_table`、不写 `force_val/force_active`、不调用任何会写状态的 OPLUS 函数；只允许 `register_kprobe`（pre_handler 只读寄存器与内存）与 `printk`。
2. 探针须在 **原厂 3A DTBO** 上运行并输出基线：`curr_max_ma=3000`、`pps_over_high_or_low_current` 原值、`pps_ibat_over_*=4400`、`protocol_list` PPS=33、第三方曲线行 `target_ibus` 最大值 3000。
3. 验收输出（kmsg 可读）：`chip` 地址（脱敏后打印低位或哈希）、`votable` 地址、`num_votes`、各 voter 的 `name/enabled/value`、`limits` 关键字段、`third_curve_strategy` 指针与 `puc_strategy` 的 `soc_curves` 指针、`cpa` 与 `protocol_prio_table` 5 项、指纹校验结果（每项命中/不命中）。
4. 探针不得依赖硬编码偏移：所有偏移由第 4 节算法在运行时推导；若指纹不匹配，打印 `FAIL` 并退出，不写。
5. **Phase 4 前**必须把手机还原为原厂 3A DTBO 并实测一次（确认 `curr_max_ma=3000`、`protocol_list` PPS=33），否则无法证明 55W 是本次修补带来的。

**风险登记**

| 风险 | 等级 | 缓解 |
| --- | --- | --- |
| 结构体布局随 OTA 漂移 | 中 | ≥4 字段白名单 + 失败即中止；每次启动重新推导 |
| `kptr_restrict=2` 无法取地址 | 低 | 全部通过 kprobe 入口参数拿指针，不查 kallsyms 地址 |
| kprobe 命中在原子上下文 | 中 | handler 只读寄存器/打印限速，写操作放 workqueue |
| `force_active` 绕过 `IC_VOTER` | 中 | 纯原厂模式不用 `force_active`，只改 `MAX_VOTER` 槽位 |
| 第三方曲线堆数组布局未知 | 中 | Phase 3 只读打印 `soc_curves` 指针与首行，确认 stride 后再设计写路径 |
| `limits` 字段可能无读者 | 低 | Phase 3 只读抓取确认；若确认无读者则仅保留兼容性写入 |
| `cvchg` 与 `force_val` 冲突 | 中 | 两种模式分开：cvchg 模式不改 `MAX_VOTER`，纯原厂模式不写 `force_val` |
| GKI 头文件/符号不可用 | 中 | Phase 3 先做编译可行性检查；不可用则退回「仅静态验证 + 只读脚本」 |

**Phase 2 门禁**：本报告结论为 **Go（有条件）**；**立即停止**，不进入 Phase 3、不编写任何 C/KO 代码，等人工审查拍板后再放行。
