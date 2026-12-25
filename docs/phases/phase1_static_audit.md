# Phase 1 静态逆向审计报告：一加 Ace 5 Pro 55W PPS 免改 DTBO 预研

- 审计对象：`assets/oplus_chg_v2.ko`（11,729,208 字节，ELF64 AArch64，ET_REL），对照 `assets/ufcs_class.ko`
- 审计方式：**100% 离线**。未执行任何 `adb` 命令，未触碰手机；未触碰 `ace5pro-menghua-tool` 与 `ace5pro-dtbo-tweaker`；无任何 Git 操作；未安装任何软件或 pip 包
- 审计时间：2026-12-25（本机时间）
- 所有脚本与中间产物：`scripts/`、`raw/`

---

## 第 1 节：审计环境与方法说明

### 1.1 工具能力实测（Step 0）

WSL Ubuntu-22.04 内 `objdump -i` 的目标列表只有 `elf64-x86-64`、`elf32-i386`、`elf32-iamcu`、`elf32-x86-64`、`pei-i386`、`pei-x86-64`，**没有 `aarch64` / `elf64-littleaarch64`**；也不存在 `aarch64-linux-gnu-objdump` / `aarch64-linux-gnu-readelf`。因此按任务书要求走 **pyelftools 0.33 + 自写 ARM64 解码器** 路线，未安装任何包。

| 能力 | 实测结果 | 本审计用法 |
| --- | --- | --- |
| `objdump -i` AArch64 | 不支持（仅 x86 系列） | 不使用 |
| `aarch64-linux-gnu-objdump` | 不存在 | 不使用 |
| `readelf` / `nm` / `strings`（binutils 2.38） | 可用 | 辅助核对节区与符号 |
| WSL `python3` + `pyelftools 0.33` | 可用 | ELF 节区、符号、重定位解析 |
| 自写 ARM64 解码器 | `scripts/elfutil.py` | 解码 ADRP/ADD/LDR/STR/MOV/MOVZ/MOVK/BL/CBZ/CMP 等 |
| 自写 split-BTF 解析器 | `scripts/btf.py` | 取结构体字段名与偏移（关键证据） |
| 本机 Python | 无 `pyelftools` / `capstone` | 仅用于生成报告 |

### 1.2 性能修正记录

初版 `xref` 脚本在嵌套循环里反复调用 `pyelftools` 的 `get_symbol()` 并重扫 `.rela.text`，单次运行超过 16 分钟被中断。已按以下方式重写（`scripts/xref_fast.py`）：

1. `oplus_chg_v2.ko` 一次性 `read()` 进内存，手工解析 ELF 节头、`.symtab`（`struct.iter_unpack("<IBBHQQ", …)`）与 21 个 `.rela.*` 节（`<QQq`）；
2. 建立 `(目标节索引, 目标偏移) -> [重定位]` 的 O(1) 字典索引，字符串只在 `.rodata*` 里用 `bytes.find` 扫一遍；
3. 函数反查用 `bisect_right` 在按 `(shndx, st_value)` 排序的 `STT_FUNC` 数组上定位。

重写后**全流程 0.3 秒**（含 206,422 条重定位与 6,781 个函数），单次运行均有 `[耗时]` 输出。本报告后续所有地址、偏移、函数名均来自该脚本输出。

### 1.3 `oplus_chg_v2.ko` 节区与符号概况

| 项目 | 数值 |
| --- | --- |
| 文件大小 | 11,729,208 字节 |
| `.text` | 2,969,660 字节（文件偏移 0x5b800） |
| `.rodata.str1.1` | 1,362,444 字节 |
| `.rodata` | 148,736 字节 |
| `.data` | 245,992 字节 |
| `.bss` | 82,537 字节（NOBITS） |
| `.BTF` | 759,176 字节（split BTF） |
| `.symtab` | 23,105 个符号，其中 `STT_FUNC` 6,781 个 |
| 重定位 | 206,422 条（`.rela.text` 191,711 条） |
| 编译信息 | clang 18 / LLD，`.modinfo` 存在 |

**BTF 说明（重要，供复现）**：本模块的 `.BTF` 是 **split BTF**，类型 ID 从 141,765 起算、字符串偏移以 2,495,350 为基址。初版按 0 起算导致结构体字段名错位；用 `.symtab` 函数名做交叉校验（修复后 6,394/6,498 匹配，剩余为编译器内部名）并核对 `name_off` 全部落在字符串起始位置（8,038/8,038）后确认上述基准正确。字段偏移全部来自 BTF，并与反汇编中的 `[x19, #0x…]` 逐条互验。

**关键结构体（BTF 实测）**

| 结构体 | 大小 | 关键字段（偏移） |
| --- | --- | --- |
| `struct oplus_pps` | 0xcb0 | `+0x0a0 pps_ic`、`+0x0d0 pps_curr_votable`、`+0x888 oplus_pps_config`、`+0x938 oplus_pps_limits`、`+0xb64 target_curr_ma`、`+0xb68 target_vbus_mv` |
| `struct oplus_pps_config` | 0x28 | `+0x000 target_vbus_mv`、`+0x008 curr_max_ma`、`+0x010 curve_strategy_name`、`+0x018/+0x01c curr_max_ma_percent_75/85`、`+0x020 pps_full_recheck_temp` |
| `struct oplus_pps_limits` | 0xe8 | `+0x070 pps_strategy_normal_current`、`+0x088..0x0a0 pps_strategy_high_current0..2 / low_current2..0`、`+0x0b4 pps_over_high_or_low_current`、`+0x0c8 pps_full_warm_vbat`、`+0x0e0/+0x0e4 pps_ibat_over_third/oplus` |
| `struct oplus_ufcs` | 0x2830 | `+0xe08 oplus_ufcs_config`、`+0xecc oplus_ufcs_limits` |
| `struct oplus_ufcs_config` | 0x40 | `+0x004 curr_max_ma` |
| `struct oplus_cpa` | 0x510 | `+0x328 protocol_supported_type`、`+0x32c protocol_prio_table[6]` |
| `struct oplus_cpa_protocol_info` | 0x10 | `+0x000 protocol`、`+0x004 power_mw`、`+0x008 max_power_mw`、`+0x00c max_power_dynamic` |

### 1.4 字符串交叉引用方法

对每个 DT 属性字符串：在 `.rodata*` 中定位所有出现位置 → 查 `(节, 偏移)` 重定位索引（命中 ARM64 `R_AARCH64_ADR_PREL_PG_HI21`(275) + `R_AARCH64_ADD_ABS_LO12_NC`(277) 对，addend 即字符串偏移）→ 用 `bisect` 反查所属函数。每个属性字符串都精确命中 1 个解析函数（见第 2 节），未发现第二处解析点。

---

## 第 2 节：《属性消费边界矩阵》

**统一结论（先给答案）**：所有 PPS 充电门限属性都在 **`oplus_pps_probe()`（0xac080，8756 字节）** 内一次性解析，写入 `struct oplus_pps` 的 `config`（`+0x888`）与 `limits`（`+0x938`）子结构；**没有任何一条在 probe 期被写进 ADSP 固件或电荷泵寄存器**。`oplus_ufcs_probe()`（0x66314）解析 UFCS 的同名属性，写入 `oplus_ufcs` 的 `config`（`+0xe08`）与 `limits`（`+0xecc`）。`oplus_cpa_probe()`（0x5c274）解析 `oplus,protocol_list`。重插拔/运行期不会重读这些 DT 属性（字符串 xref 只有 probe 一处）。

> 说明：下表中「是否下发 ADSP/硬件」指 **该 DT 数值本身** 是否被写入固件/寄存器；运行期由 `target_curr_ma` 计算出的请求值走 ADSP，见第 3、4 节。

### 2.1 PPS 节点（`oplus,pps_charge`，由 `oplus_pps_probe` 解析）

| DT 属性名 | 解析函数 | 存储目标（BTF 验证） | 是否下发 ADSP/硬件 | 生效时机 | 是否必须同步修改 |
| --- | --- | --- | --- | --- | --- |
| `oplus,target_vbus_mv` | `oplus_pps_probe` | `chip+0x888` = `config.target_vbus_mv`（缺省 11000） | 否 | probe 一次 | 否（保持 11000） |
| `oplus,curr_max_ma` | `oplus_pps_probe` | `chip+0x890` = `config.curr_max_ma`（缺省 3000） | 否 | probe 一次 | **必须**（直接决定 `PPS_CURR` 的 `MAX_VOTER`） |
| `oplus,curr_max_ma_percent` | `oplus_pps_probe` | `chip+0x8a0` / `+0x8a4` = `config.curr_max_ma_percent_75/85` | 否 | probe 一次 | 视方案（档位百分比） |
| `oplus,curve_strategy_name` | `oplus_pps_probe` | `chip+0x898` = `config.curve_strategy_name` | 否 | probe 一次 | 否 |
| `oplus,pps_full_recheck_temp` | `oplus_pps_probe` | `chip+0x8a8` = `config.pps_full_recheck_temp` | 否 | probe 一次 | 否 |
| `oplus,pps_warm_allow_vol` | `oplus_pps_probe` | `chip+0x954` = `limits.pps_warm_allow_vol`（缺省 4000） | 否 | probe 一次 | 否（安全门限） |
| `oplus,pps_warm_allow_soc` | `oplus_pps_probe` | `chip+0x958` = `limits.pps_warm_allow_soc`（缺省 50） | 否 | probe 一次 | 否 |
| `oplus,pps_strategy_normal_current` | `oplus_pps_probe` | `chip+0x9a8` = `limits.pps_strategy_normal_current` | 否 | probe 一次 | **建议同步**（正常温区档位电流） |
| `oplus,pps_over_high_or_low_current` | `oplus_pps_probe` | `chip+0x9ec` = `limits.pps_over_high_or_low_current` | 否 | probe 一次 | **必须**（软件过流/异常门限，当前 5000） |
| `oplus,pps_strategy_high_current` | `oplus_pps_probe` | `chip+0x9c0..0x9d8` = `limits.pps_strategy_high_current0..2` 与 `low_current2..0`（6 元素数组重排） | 否 | probe 一次 | **建议同步**（温区高档电流表） |
| `oplus,pps_ibat_over_third` | `oplus_pps_probe` | `chip+0xa18` = `limits.pps_ibat_over_third` | 否 | probe 一次 | **必须**（软件 ibat 过流保护） |
| `oplus,pps_ibat_over_oplus` | `oplus_pps_probe` | `chip+0xa1c` = `limits.pps_ibat_over_oplus` | 否 | probe 一次 | **必须**（软件 ibat 过流保护） |
| `oplus,pps_full_cool_sw_vbat` | `oplus_pps_probe` | `chip+0x9f4` = `limits.pps_full_cool_sw_vbat` | 否 | probe 一次 | 否（充电截止电压） |
| `oplus,pps_full_normal_sw_vbat` | `oplus_pps_probe` | `chip+0x9f8` = `limits.pps_full_normal_sw_vbat` | 否 | probe 一次 | 否 |
| `oplus,pps_full_normal_hw_vbat` | `oplus_pps_probe` | `chip+0x9fc` = `limits.pps_full_normal_hw_vbat` | 否 | probe 一次 | 否 |
| `oplus,pps_full_warm_vbat` | `oplus_pps_probe` | `chip+0xa00` = `limits.pps_full_warm_vbat` | 否 | probe 一次 | 否 |
| `oplus,pps_full_cool_sw_vbat_third` | `oplus_pps_probe` | `chip+0xa04` = `limits.pps_full_cool_sw_vbat_third` | 否 | probe 一次 | 否 |
| `oplus,pps_full_normal_sw_vbat_third` | `oplus_pps_probe` | `chip+0xa08` = `limits.pps_full_normal_sw_vbat_third` | 否 | probe 一次 | 否 |
| `oplus,pps_full_normal_hw_vbat_third` | `oplus_pps_probe` | `chip+0xa0c` = `limits.pps_full_normal_hw_vbat_third` | 否 | probe 一次 | 否 |
| `oplus,pps_timeout_third` | `oplus_pps_probe` | `chip+0xa10` = `limits.pps_timeout_third` | 否 | probe 一次 | 否 |
| `oplus,pps_timeout_oplus` | `oplus_pps_probe` | `chip+0xa14` = `limits.pps_timeout_oplus` | 否 | probe 一次 | 否 |
| `oplus,pps_bcc_max_curr` / `min_curr` / `exit_curr` | `oplus_pps_probe` | `chip+0xb74` / `+0xb78` / `+0xb7c`（`oplus_pps` 顶层） | 否 | probe 一次 | 视方案 |
| `oplus,pps_low_temp` | `oplus_pps_probe` | `chip+0x960` = `limits.pps_low_temp` | 否 | probe 一次 | 否（温区门限） |
| `oplus,pps_little_cool_high_temp` | `oplus_pps_probe` | `chip+0x970` = `limits.pps_little_cool_high_temp` | 否 | probe 一次 | 否 |
| `oplus,pps_normal_low_pre_temp` | `oplus_pps_probe` | `chip+0x974` = `limits.pps_normal_low_pre_temp` | 否 | probe 一次 | 否 |
| `oplus,pps_charge_strategy_temp` | `oplus_pps_probe` | 7 元素读入栈数组；个数写入 `chip+0x984` = `limits.pps_strategy_temp_num` | 否 | probe 一次 | 否 |
| `oplus,pps_charge_strategy_soc` | `oplus_pps_probe` | 7 元素写入 `chip+0x988..0x9a0` = `limits.pps_strategy_soc_over_low..soc_high`；个数写入 `chip+0x9a4` = `limits.pps_strategy_soc_num` | 否 | probe 一次 | 否 |
| `oplus,pps_strategy_batt_high_temp` | `oplus_pps_probe` | 读入栈数组后写入 `limits` 温度回差字段 | 否 | probe 一次 | 否 |
| `oplus,pps_low_curr_full_strategy_temp` | `oplus_pps_probe` | 读入栈数组后写入 `limits` 低电流截止温区字段 | 否 | probe 一次 | 否 |
| `oplus,delta_vbus` | `oplus_pps_probe` | `chip+0xbfc` = `oplus_pps.delta_vbus[7]` | 否 | probe 一次 | 否 |
| `oplus,temperature_strategy_name` | `oplus_pps_probe` | `chip+0x858` = `oplus_pps.temperature_strategy_name` | 否 | probe 一次 | 否 |
| `oplus,lift_vbus_use_cpvout` / `oplus,process_close_cp_item` / `oplus,enable_pps_reboot_notifier` / `oplus,fastchg_cpu_qos` / `oplus,pps_enable_pps_status` | `oplus_pps_probe`（`of_find_property` 布尔判定） | 对应 `oplus_pps` 布尔字段 | 否 | probe 一次 | 否 |
| `oplus,cp_ic` / `oplus,impedance_unit` | `oplus_pps_probe`（phandle） | `chip+0xa8` / `chip+0x878` | 否 | probe 一次 | 否 |
| `oplus,temperature_strategy_data` | `oplus_pps_probe`（`oplus_chg_strategy_read_data`） | `chip+0x860` 缓冲区 | 否 | probe 一次 | 否 |
| `pps_charge_third_strategy` / `pps_charge_oplus_strategy` / `pps_oplus_lcf_strategy` / `pps_third_lcf_strategy` | `oplus_pps_probe`（`of_get_child_by_name` + `oplus_chg_strategy_alloc_by_node`） | `chip+0x7f0/0x7e8/0x808/0x840` 等 `struct oplus_chg_strategy *` | 否 | probe 一次 | 视方案 |

### 2.2 UFCS 节点（`oplus,ufcs_charge`，由 `oplus_ufcs_probe` 解析）

| DT 属性名 | 解析函数 | 存储目标（BTF 验证） | 是否下发 ADSP/硬件 | 生效时机 | 是否必须同步修改 |
| --- | --- | --- | --- | --- | --- |
| `oplus,target_vbus_mv` | `oplus_ufcs_probe` | `chip+0xe08` = `ufcs_config.target_vbus_mv` | 否 | probe 一次 | 否 |
| `oplus,curr_max_ma` | `oplus_ufcs_probe` | `chip+0xe0c` = `ufcs_config.curr_max_ma` | 否 | probe 一次 | **必须**（UFCS 侧独立上限，与 PPS 是两套） |
| `oplus,curr_max_ma_percent` | `oplus_ufcs_probe` | `chip+0xe30` / `+0xe34` = `ufcs_config.curr_max_ma_percent_75/85` | 否 | probe 一次 | 视方案 |
| `oplus,ufcs_strategy_high_current` | `oplus_ufcs_probe` | `limits` 高档/低档电流字段 | 否 | probe 一次 | **建议同步** |
| `oplus,ufcs_strategy_normal_current` | `oplus_ufcs_probe` | `chip+0xf18` = `ufcs_limits.ufcs_strategy_normal_current` | 否 | probe 一次 | **建议同步** |
| `oplus,ufcs_over_high_or_low_current` | `oplus_ufcs_probe` | `chip+0xf5c` = `ufcs_limits.ufcs_over_high_or_low_current` | 否 | probe 一次 | **必须** |
| `oplus,ufcs_ibat_over_third` / `oplus` | `oplus_ufcs_probe` | `chip+0xf88` / `+0xf8c` = `ufcs_limits.ufcs_ibat_over_third/oplus` | 否 | probe 一次 | **必须** |
| `oplus,ufcs_ibus_over_oplus` | `oplus_ufcs_probe` | `chip+0xf90` = `ufcs_limits.ufcs_ibus_over_oplus` | 否 | probe 一次 | **必须**（ibus 保护） |
| `oplus,ufcs_full_*_vbat` / `oplus,ufcs_timeout_*` / 温区 / SOC 属性 | `oplus_ufcs_probe` | `ufcs_limits` 对应字段 | 否 | probe 一次 | 否 |

### 2.3 CPA 节点（`soc/oplus,cpa`，由 `oplus_cpa_probe` 解析）

| DT 属性名 | 解析函数 | 存储目标 | 是否下发 ADSP/硬件 | 生效时机 | 是否必须同步修改 |
| --- | --- | --- | --- | --- | --- |
| `oplus,protocol_list` | `oplus_cpa_probe` | `cpa+0x32c + i*0x10` = `protocol_prio_table[i].protocol` 与 `.power_mw` | 否 | probe 一次 | 视方案（见 3.5） |
| `oplus,default_protocol_list` | `oplus_cpa_probe` | `cpa+0x318` 起默认协议列表 | 否 | probe 一次 | 否 |
| `oplus,protocol_wait_list` | `oplus_cpa_probe` | `cpa+0x468` 起 `protocol_wait_table[6]` | 否 | probe 一次 | 否 |
| `oplus,region_id` / `oplus,bc12_check_timeout_ms` | `oplus_cpa_probe` | 对应字段 | 否 | probe 一次 | 否 |

### 2.4 全局扫描：是否遗漏隐藏门限

- 在 `oplus_chg_v2.ko` 全部 6,781 个函数中检索 `pps` 函数名并扫描 `MOVZ` 立即数 3000 / 4400 / 5000 / 6400 / 9100 / 11000：命中仅 6 处，逐条核对后**只有 2 处是电流语义**（`oplus_pps_probe` 的缺省 11000/3000），其余为 `oplus_pps_cp_watchdog_enable(chip, 5000)`（**5000 毫秒看门狗**）与时间比较常量（2000/3000），以及 `oplus_pps_switch_to_normal` 里对 DPDM 开关 IC 的固定参数（5000/3000）。
- 模块中**不存在 4400 常量**，也不存在名为 `*4400*` 的属性；本机 DT 的过流门限是 `pps_ibat_over_oplus/third = 6400`（Phase 0 实测），任务书提到的 4400 在本 KO 与本机 DT 中均无对应物。
- 未发现第二处解析 `oplus,curr_max_ma` 的函数（只有 `oplus_pps_probe` 与 `oplus_ufcs_probe` 各一处）。
- `oplus,voocphy_support` 不在 PPS 驱动解析，而在 **`oplus_vooc_probe`（0x3826c）**；`oplus_spec,voocphy_ibat_over_current`（10500）在 **`oplus_voocphy_parse_batt_curves`（0x2845dc）**。`oplus_spec,voocphy_vooc_cp_max_ibus` 在本 KO 中无 xref（由其它模块解析）。

---

## 第 3 节：PPS 5A 握手全链路与 `PPS_CURR` / `oplus,cpa` 交叉校验

### 3.1 `PPS_CURR` 的 `MAX_VOTER` 投票源头（关键结论）

证据链（`oplus_pps_probe`，地址为 `.text` 偏移）：

```
0x0ad51c  adrp x0, "PPS_CURR"                 ; votable 名
0x0ad52c  mov  w1, wzr                        ; votable type
0x0ad530  mov  x3, x19                        ; data = chip
0x0ad534  bl   create_votable
0x0ad540  str  x0, [x19, #0xd0]               ; chip->pps_curr_votable
...
0x0ad568  ldr  w3, [x19, #0x890]              ; 值 = chip->config.curr_max_ma
0x0ad56c  adrp x1, "MAX_VOTER"
0x0ad578  movz w2, #0x1                       ; en = true
0x0ad580  bl   vote                           ; vote(pps_curr_votable, "MAX_VOTER", 1, curr_max_ma, 0)
```

- **`MAX_VOTER` 只在 `oplus_pps_probe()` 中投一次**，取值就是 `chip->config.curr_max_ma`（`chip+0x890`），而该字段来自 DT `oplus,curr_max_ma`，缺省 3000（`0x0ac184 movz w8, #0xbb8`）。
- 全模块 `MAX_VOTER` 字符串共 20 处 xref，除 PPS 外分别属于 `oplus_wired_plugin_work`、`oplus_wired_charger_current_changed_work`、`oplus_ufcs_probe`、`oplus_chg_wls_*`；**PPS 侧仅 probe 这一处**。因此重插拔/运行期不会重投该票，`PPS_CURR` 的 3A/5A 上限在模块 probe 后就固定为 `config.curr_max_ma`。
- 这与 Phase 0 实测完全一致：本机 DT `curr_max_ma=5000` → `.dtbo_caps DTBO_PPS_MA=5000` → `/proc/oplus-votable/PPS_CURR/status` 的 `MAX_VOTER en=1 v=5000`、`effective=5000`。

### 3.2 `PPS_CURR` 其它投票点与生效路径

| 环节 | 证据 | 说明 |
| --- | --- | --- |
| `MAX_VOTER` | `0x0ad568..0x0ad580` | probe 一次，值 = `config.curr_max_ma` |
| `IC_VOTER` | `oplus_pps_set_ic_pps_curr_vote`（0xb4e0c）：`ldr x0,[x19,#0xd0]` → `vote(..., "IC_VOTER", 1, cp_iin_max, 0)`（0xb4ef8..0xb4f0c） | 取电荷泵 IC 的 `iin_max`（IC func 0x13d）作为软件上限，运行期会更新 |
| 外部按名访问 | `battery_psy_set_prop`、`cancel_limit_cur`、`oplus_dcb_protect_check`、`oplus_smart_chg_quick_mode_check_work`、`bcc_current_store`、`oplus_gki_comm_subs_callback` 引用字符串 `"PPS_CURR"` | 通过 votable 名称读写，属对外接口/保护路径 |
| effective → 驱动 | `oplus_pps_curr_vote_callback`（0xb70c0）：`str w2, [x1, #0xb64]` | `x1 = chip`（votable 的 data），把 effective 值写入 `chip->target_curr_ma`（`+0xb64`） |
| target 消费 | `oplus_third_pps_target_voltage_check`、`oplus_pps_set_soc_current`、`oplus_pps_variables_init` 读取 `chip+0xb64` | 与电压/温度/SOC 策略一起计算最终请求 |
| 下发 | `oplus_pps_pdo_set`（0xb5360）：`ldr x0,[x20,#0xa0]`（pps_ic）→ `oplus_chg_ic_debug_get_func(ic, 0x3e9)` → 间接调用 `(ic, vol_mv, curr_ma)`；随后 `str w19,[x20,#0xb6c]`（curr_set_ma）、`str w21,[x20,#0xb70]`（vol_set_mv） | 0x3e9 = PPS PDO 设置，路由到 `oplus_chg_adsp_pps_get_func` 的 0x3e9..0x3f4 分支 → `oplus_chg_set_pps_config` |
| ADSP 写入 | `oplus_chg_set_pps_config`（0x24c96c）：`movz x23,#0x800a; movk x23,#0x1,lsl#32` → `battery_chg_write(ic, &msg, 0x18)`（0x24c9f0），msg 内带 vol/cur | 经 PMIC GLINK 把**请求值**发给 ADSP，不是 DT 门限 |

**结论**：`PPS_CURR` 的 5A 上限是**纯软件 votable 上限**，源头单一（`oplus_pps_probe` 的 `MAX_VOTER`），不存在 probe 之后的重投或硬件固化。`curr_max_ma` 的改变只需让 `oplus_pps_probe` 读到 5000（当前 DT 已是 5000），或在该字段上做等价的内存修补；无需改动硬件寄存器。

**补充（投票点全量扫描）**：以「`ldr x0,[xN,#0xd0]` + `bl vote`」模式扫描 `.text`，PPS 驱动内对 `pps_curr_votable` 的投票点共 13 处：`oplus_pps_set_ic_pps_curr_vote`(IC_VOTER)、`oplus_pps_sub_btb_connnect_check`、`oplus_pps_force_exit`(3 处)、`oplus_pps_set_soc_current`、`oplus_pps_soft_exit`(3 处)、`oplus_pps_subscribe_comm_topic`、`oplus_pps_comm_subs_callback`、`oplus_pps_plc_disable`、`oplus_pps_plc_set_ibus`。这些投票点使用的 voter 名都不是 `MAX_VOTER`（`MAX_VOTER` 字符串在 PPS 侧仅 probe 一处 xref），因此它们只影响各自的使能/保护语义，不改变 3A/5A 上限。

### 3.3 线材 / E-Marker / PDO 筛选

- 本 KO 中与 PPS 线材信息相关的唯一入口是 IC 功能 `pps_get_cable_info`（`ic_auto_debug_oplus_ic_func_pps_get_cable_info`，字符串 xref 0x48af），由 ADSP 侧上报；PPS 驱动内**没有**对 5A E-Marker 的独立软件判定分支，也没有 5A/3A 字面量常量（除上述默认值与看门狗时间）。
- PDO 筛选由 `oplus_pps_pdo_set` 与状态机（`oplus_pps_monitor_work`、`oplus_pps_switch_check_work`）完成，输入为 ADSP 上报的 PDO 列表与 `target_curr_ma`；驱动不维护「3A APDO 白名单」。
- 本机 Phase 0 已实测：5A DTBO 下 `effective=5000`，说明 ADSP 侧至少接受 5000mA 的请求值。

### 3.4 温区档位与曲线表

- 温区门限写入 `limits`：`pps_low_temp`(0x960)、`pps_little_cool_high_temp`(0x970)、`pps_normal_low_pre_temp`(0x974) 等；`oplus,pps_charge_strategy_soc`（7 元素）写入 `limits+0x50..0x68` 的 `pps_strategy_soc_over_low..soc_high`，个数写入 `limits+0x6c`（`pps_strategy_soc_num`，`chip+0x9a4`）；`oplus,pps_charge_strategy_temp`（7 元素）读入栈数组，个数写入 `limits+0x4c`（`pps_strategy_temp_num`，`chip+0x984`）。
- 高档电流表 `oplus,pps_strategy_high_current`（6 元素，本机 `[5000,4000,3000,5000,5000,4000]`）在 probe 内被重排写入 `limits+0x88..0xa0`（`pps_strategy_high_current0..2` 与 `low_current2..0`）；`pps_strategy_normal_current` 写入 `limits+0x70`。
- `oplus_pps_current_to_level`（0xabcd0）用固定阈值 2000/2400/3000/3400 把电流分档（level 1..4），仅用于分档判断，不是上限。
- 曲线表对象：`g_pps_current_table`（.rodata 0x14bb8，240 字节）、`g_pps_cp_current_table`（0x14ae0，216 字节）、`pps_cool_down_oplus_curve`（0x149f4）、`pps_cp_cool_down_oplus_curve`（0x14a70）；由 `oplus_pps_get_curve_ibus`、`oplus_pps_apply_ccd` 等消费。

### 3.5 `oplus,protocol_list` 功率预算链

`oplus_cpa_probe`（0x5c274）内：

```
0x05c760  adrp x25, "oplus,protocol_list"
0x05c768  add  x27, x19, #0x32c              ; &cpa->protocol_prio_table[0]
0x05c794  add  x27, x27, #0x10               ; 每条 16 字节
0x05c7bc  bl   of_property_read_u32_index   ; 读偶数下标 -> 协议号
0x05c800  str  w4, [x27, #0x0]               ; protocol_prio_table[i].protocol
0x05c828  bl   of_property_read_u32_index   ; 读奇数下标 -> 功率
...
0x05c80c  ldr/str w9, [x19, #0x328]          ; protocol_supported_type 位图
```

- `[4,100, 3,100, 2,55, 1,18, 5,18]` 解析为 5 条 `{protocol, power_mw}`：协议 4→100、3→100、2(PPS)→55、1→18、5→18，存入 `cpa->protocol_prio_table[i]`（`+0x32c + i*0x10`）。
- 该值的消费方是 CPA 的功率/优先级管理：`oplus_cpa_protocol_get_power`（0x5b720）、`oplus_cpa_protocol_get_max_power`（0x5b878）、`oplus_cpa_protocol_set_power`（0x5addc）、`oplus_cpa_protocol_set_max_power`（0x5aba4）、`oplus_cpa_get_actual_used_power`（0x5ba6c）、`cpa_power_get`（sysfs，0x54c00）、`state_keep_update_cpa_power`（0x223994）、`oplus_pps_publish_cpa_power`（0xb5420）、`oplus_pps_update_cpa_power`（0xb8be4）。
- **它不参与 `PPS_CURR` 的投票**：`PPS_CURR` 的 13 处投票点中没有一处传入 `protocol_prio_table[i].power_mw`；带 `MAX_VOTER` 的只有 probe 的 `config.curr_max_ma`，带 `IC_VOTER` 的只有 `oplus_pps_set_ic_pps_curr_vote` 的 CP `iin_max`。
- 因此：55W 这个数只影响 CPA 的「宣称功率/优先级/功率预算」上报与选择，**不是** PPS 电流上限的封顶值。5A 方案中它是**可选项**（若要求上报功率与 5A 一致，可同步改为 5*11=55W 对应值或保持），不影响 `MAX_VOTER` 生效。

### 3.6 交叉校验清单（必须同步放开的参数集合）

| 环节 | 当前值（Phase 0 实测） | 是否需改 | 依据 |
| --- | --- | --- | --- |
| `oplus,pps_charge/oplus,curr_max_ma` | 5000 | 已满足（若回退到 3A DTBO 需改回 5000） | 3.1，直接决定 `MAX_VOTER` |
| `oplus,pps_charge/oplus,pps_over_high_or_low_current` | 5000 | 需 ≥ 目标电流 | `limits+0xb4`，软件过流门限 |
| `oplus,pps_charge/oplus,pps_ibat_over_oplus` / `_third` | 6400 / 6400 | 需 ≥ 目标 ibat | `limits+0xe4` / `+0xe0` |
| `oplus,pps_charge/oplus,pps_strategy_normal_current` | 5000 | 建议 ≥ 目标 | `limits+0x70` |
| `oplus,pps_charge/oplus,pps_strategy_high_current` | [5000,4000,3000,5000,5000,4000] | 建议同步 | `limits+0x88..0xa0` |
| `oplus,pps_charge/oplus,curr_max_ma_percent` | 75/85 两档 | 视方案 | `config+0x18/+0x1c` |
| `oplus,ufcs_charge/oplus,curr_max_ma` | 9100 | 不需（UFCS 侧已足够） | 独立上限 |
| `oplus,ufcs_charge/oplus,ufcs_over_high_or_low_current` | 9100 | 不需 | 独立 |
| `oplus,ufcs_charge/oplus,ufcs_ibat_over_oplus` | 10500 | 不需 | 独立 |
| `oplus,ufcs_charge/oplus,ufcs_ibus_over_oplus` | 11000 | 不需 | 独立 |
| `oplus,cpa/oplus,protocol_list` 中 PPS=55 | 55 | 可选（仅功率上报） | 3.5 |
| `oplus,voocphy_support` | 空属性（0 字节） | 不改 | `oplus_vooc_probe` 解析 |
| `oplus_spec,voocphy_ibat_over_current` | 10500 | 不改（硬件保护） | `oplus_voocphy_parse_batt_curves` |

**必须同步修改的最小集合（若未来需要从 3A 基线拉起到 5A）**：`oplus,curr_max_ma`（PPS）、`oplus,pps_over_high_or_low_current`、`oplus,pps_ibat_over_oplus`、`oplus,pps_ibat_over_third`、`oplus,pps_strategy_normal_current`、`oplus,pps_strategy_high_current`。前 4 项是硬门限，后 2 项是温区档位电流；其余 vbats/timeout/温区/SOC 属安全保护，不应放大。

---

## 第 4 节：ADSP / 充电泵硬件耦合度结论

**明确回答：不存在绕不开的 ADSP/硬件 3A 锁定。**

证据：

1. **probe 期无硬件写入**：`oplus_pps_probe` 的完整调用序列（`raw/trace_pps_probe.txt`）只包含 `devm_kmalloc`、`__mutex_init`、`oplus_get_node_by_type`、`of_*`、`oplus_chg_strategy_*`、`create_votable`/`vote`、`misc_register`、`oplus_imp_node_register`、`init_timer_key` 等；**没有任何 `battery_chg_write`、`oplus_chg_ic_*` 或 I2C 写**。DT 门限全部只落在驱动私有结构体。
2. **门限值没有下行通道**：`oplus,curr_max_ma` → `config.curr_max_ma` → 只被 `vote(PPS_CURR, MAX_VOTER, …)` 读取（全模块仅 `0x0ad568` 一处 `ldr w3,[x19,#0x890]`）。`pps_over_high_or_low_current` / `pps_ibat_over_*` 同样只在 probe 内被写入，运行期由 PPS 状态机在本地做软件比较。
3. **ADSP 只收到请求值**：运行期 `oplus_pps_pdo_set` → IC func 0x3e9 → `oplus_chg_adsp_pps_get_func` → `oplus_chg_set_pps_config` → `battery_chg_write`（PMIC GLINK）。这是 PPS 协议正常路径（把当前请求的电压/电流发给适配器），请求值来源于 `PPS_CURR` 的 effective 与温度/SOC 策略，不是 DT 门限本身。
4. **实测反证**：Phase 0 本机已是 5A DTBO，`PPS_CURR` effective=5000，`oplus,curr_max_ma=5000`，说明 ADSP 侧没有把 5000mA 请求拦在 3A。
5. **CP 硬件侧**：电荷泵相关硬件限制（`oplus_spec,voocphy_ibat_over_current=10500`、`oplus_spec,voocphy_*_cp_max_ibus=3500`、`oplus,voocphy_support`）由 `oplus_vooc_probe` / `oplus_voocphy_parse_batt_curves` 解析，属于 VOOCPHY 驱动与硬件保护，与 PPS 的 `curr_max_ma` 是两套参数；5A 双泵场景下 `ibus` 上限 3500×2=7000 与 `ibat_over=10500` 需在 Phase 2/3 单独核算，但它们不是「3A 墙」的来源。

**保留的不确定性（必须如实说明）**：

- ADSP 固件内部是否还有独立的电流上限/PDO 过滤逻辑，本 KO 无法静态证明（固件不在审计范围）。Phase 0 的 5A 实测只证明到 5000mA 请求可被接受，不能证明更高值。
- `oplus_chg_set_pps_config` 的 msg 字段布局（vol/cur 之外的标志位）未逐字节还原，Phase 3 若做只读探针需补。
- `oplus,pps_ibat_over_oplus/third=6400` 与 `pps_over_high_or_low_current=5000` 的软件比较点未全部定位到具体指令（`limits` 字段在运行期由 `oplus_pps_monitor_work` 等函数以间接方式访问），但「probe 期只写结构体、不下发硬件」这一结论已由 probe 调用序列直接证明。

---

## 第 5 节：运行期实例入口与 ≥4 字段防偏移指纹候选清单

### 5.1 可定位性

- **没有全局静态 `g_pps_chip` / `g_cpa_chip` 指针**：`.bss`/`.data` 中 PPS/CPA 相关对象只有 `oplus_pps_driver`（.data 0x6190）、`oplus_pps_item`（.data 0x6288）、`oplus_pps_dev_fops`、`g_pps_current_table` 等，无 chip 指针全局变量。chip 通过 platform device 的 drvdata 与 mms topic 的 drvdata 关联。
- **可直接携带 chip 指针的符号（均可 kprobe）**：

| 入口 | 地址 | chip 所在寄存器 | 说明 |
| --- | --- | --- | --- |
| `oplus_pps_curr_vote_callback(votable, data, val, en)` | 0xb70c0 | `x1`（`data` 参数即 chip，`str w2,[x1,#0xb64]` 直接印证） | 最干净的运行期入口；`PPS_CURR` 变化即触发 |
| `oplus_pps_pdo_set(chip, vol_mv, curr_ma)` | 0xb5360 | `x0` | 每次下发 PDO 前触发 |
| `oplus_pps_probe(pdev)` | 0xac080 | 函数内 `x19 = devm_kmalloc(...)`（0xac0d0） | probe 期单次 |
| `oplus_mms_get_drvdata(topic)` | 由 `oplus_pps_current_to_level` 等调用 | 返回值即 chip | 需先拿到 PPS topic 指针 |
| `oplus_pps_driver` + `oplus_pps_item` | .data | — | 可通过 platform 设备遍历拿 drvdata |

- `CONFIG_KALLSYMS_ALL=y`（Phase 0），上述符号（含 static 函数）都在 kallsyms 中，kprobe 可按名解析；`kptr_restrict=2` 只隐藏地址，不影响 kprobe 按名注册。

### 5.2 ≥4 字段防偏移指纹候选（chip 基址 `struct oplus_pps`）

以下字段值均来自 Phase 0 实测 DT 与 BTF 偏移，可在运行期直接读出比对：

| 序号 | chip 偏移 | 字段 | 实测值 | 备注 |
| --- | --- | --- | --- | --- |
| 1 | +0x888 | `config.target_vbus_mv` | 11000 (0x2af8) | 缺省也是 11000，弱特征 |
| 2 | +0x890 | `config.curr_max_ma` | 5000 (0x1388) | 3A 基线下为 3000，区分 3A/5A |
| 3 | +0x9ec | `limits.pps_over_high_or_low_current` | 5000 | 与 #2 联动 |
| 4 | +0x9a8 | `limits.pps_strategy_normal_current` | 5000 | |
| 5 | +0x9f4 | `limits.pps_full_cool_sw_vbat` | 4500 | |
| 6 | +0x9fc | `limits.pps_full_normal_hw_vbat` | 4540 | 唯一性较好 |
| 7 | +0xa00 | `limits.pps_full_warm_vbat` | 4130 | 唯一性较好 |
| 8 | +0xa14 | `limits.pps_timeout_oplus` | 14888 | 唯一性最好 |
| 9 | +0xa1c | `limits.pps_ibat_over_oplus` | 6400 | 与 #2 联动 |
| 10 | +0x9c0..+0x9d8 | `limits.pps_strategy_high_current0..2 / low_current2..0` | [5000,4000,3000,5000,5000,4000] | 6 连读，强特征 |

**建议指纹组合（≥4 字段，按稳健性排序）**：`target_vbus_mv==11000` ∧ `curr_max_ma ∈ {3000,5000}` ∧ `pps_full_warm_vbat==4130` ∧ `pps_timeout_oplus==14888` ∧ `pps_ibat_over_oplus∈{6400,4400}` ∧ `pps_over_high_or_low_current∈{3000,5000}`。其中 `timeout_oplus=14888`、`full_warm_vbat=4130`、`full_normal_hw_vbat=4540` 三个值组合在 0x938..0xa20 的 232 字节内几乎不可能偶然出现，适合做偏移自校验；校验失败应 fail-closed 中止。

**防偏移策略建议（Phase 2 用）**：不要硬编码 `chip+0x890`。以 `oplus_pps_curr_vote_callback` 的 `x1` 为基址，先校验上述 ≥4 字段（读 4 字节对齐、值域白名单），再定位 `config`（+0x888）与 `limits`（+0x938）块首；块内再按 `target_vbus_mv=11000` 与 `timeout_oplus=14888` 双锚点确认块偏移。`oplus_pps` 总大小 0xcb0 亦可作为辅助校验（越界即失败）。

---

## 第 6 节：关键反汇编 / 重定位 / 符号原始证据摘录

### 6.1 `oplus_pps_probe` 的 DT 解析段（`raw/disas_oplus_pps_probe.txt`）

```
0x0ac118: add  x20, x19, #0x888                  ; &chip->config
0x0ac11c: adrp x1, "oplus,target_vbus_mv"
0x0ac120: add  x1, x1, #0
0x0ac124: mov  x2, x20
0x0ac128: movz w3, #0x1
0x0ac138: bl   of_property_read_variable_u32_array
0x0ac14c: movz w8, #0x2af8                       ; 缺省 11000
0x0ac150: str  w8, [x20, #0x0]
0x0ac154: add  x20, x19, #0x890                  ; &config.curr_max_ma
0x0ac158: adrp x1, "oplus,curr_max_ma"
0x0ac170: bl   of_property_read_variable_u32_array
0x0ac184: movz w8, #0xbb8                        ; 缺省 3000
0x0ac188: str  w8, [x20, #0x0]
0x0ac18c: adrp x1, "oplus,curr_max_ma_percent"
0x0ac1a4: bl   of_property_read_variable_u32_array
0x0ac1c0: str  w3, [x19, #0x8a0]                 ; percent_75
0x0ac1c4: str  w4, [x19, #0x8a4]                 ; percent_85
```

### 6.2 `limits` 段（同一函数）

```
0x0ac7b8: add  x20, x19, #0x954                  ; limits+0x1c
0x0ac7bc: adrp x1, "oplus,pps_warm_allow_vol"
0x0ac7d4: bl   of_property_read_variable_u32_array
0x0ac7dc: movz w8, #0xfa0                        ; 缺省 4000
0x0ac7e0: str  w8, [x20, #0x0]
0x0ac810: add  x23, x19, #0x9a8                  ; limits+0x70 normal_current
0x0ac83c: add  x25, x19, #0x9ec                  ; limits+0xb4 over_high_or_low
0x0ac858: bl   of_property_read_variable_u32_array   ; "oplus,pps_over_high_or_low_current"
0x0aca3c: add  x20, x19, #0xa18                  ; limits+0xe0 ibat_over_third
0x0aca5c: bl   of_property_read_variable_u32_array   ; "oplus,pps_ibat_over_third"
0x0aca94: add  x21, x19, #0xa1c                  ; limits+0xe4 ibat_over_oplus
0x0acab4: bl   of_property_read_variable_u32_array   ; "oplus,pps_ibat_over_oplus"
```

### 6.3 `PPS_CURR` 创建与 `MAX_VOTER`（关键段）

```
0x0ad51c: adrp x0, "PPS_CURR"
0x0ad52c: mov  w1, wzr
0x0ad530: mov  x3, x19
0x0ad534: bl   create_votable
0x0ad540: str  x0, [x19, #0xd0]                  ; pps_curr_votable
0x0ad568: ldr  w3, [x19, #0x890]                 ; curr_max_ma
0x0ad56c: adrp x1, "MAX_VOTER"
0x0ad574: mov  x0, x23
0x0ad578: movz w2, #0x1
0x0ad57c: mov  w4, wzr
0x0ad580: bl   vote
```

### 6.4 `MAX_VOTER` 回调与 IC_VOTER

```
; oplus_pps_curr_vote_callback @0xb70c0
0x0b70c8: mov  w4, w2
0x0b70cc: str  w2, [x1, #0xb64]                  ; chip->target_curr_ma = val

; oplus_pps_set_ic_pps_curr_vote @0xb4e0c
0x0b4e30: ldr  x0, [x0, #0xa8]                   ; chip->cp_ic
0x0b4e44: movz w1, #0x13d                        ; IC func: cp get iin max
0x0b4e48: bl   oplus_chg_ic_debug_get_func
0x0b4ef8: ldr  x0, [x19, #0xd0]                  ; pps_curr_votable
0x0b4efc: adrp x1, "IC_VOTER"
0x0b4f0c: bl   vote
```

### 6.5 下发路径（PPS IC → ADSP）

```
; oplus_pps_pdo_set @0xb5360
0x0b5378: ldr  x0, [x0, #0xa0]                   ; chip->pps_ic
0x0b5384: movz w1, #0x3e9                        ; IC func: pps pdo set
0x0b538c: bl   oplus_chg_ic_debug_get_func
0x0b53bc: d63f0100                               ; 间接调用（kCFI 校验）
0x0b53c4: str  w19, [x20, #0xb6c]                ; curr_set_ma
0x0b53c8: str  w21, [x20, #0xb70]                ; vol_set_mv

; oplus_chg_set_pps_config @0x24c96c
0x24c9c4: movz x23, #0x800a
0x24c9d0: movk x23, #0x1, lsl #32
0x24c9e0: str  w21, [sp, #0x14]                  ; vol_mv
0x24c9f0: bl   battery_chg_write                 ; PMIC GLINK -> ADSP
```

### 6.6 `oplus,cpa` 的 `protocol_list` 解析

```
; oplus_cpa_probe @0x5c274
0x05c760: adrp x25, "oplus,protocol_list"
0x05c768: add  x27, x19, #0x32c                  ; &protocol_prio_table[0]
0x05c794: add  x27, x27, #0x10                   ; 每条 16 字节
0x05c7bc: bl   of_property_read_u32_index        ; 协议号
0x05c800: str  w4, [x27, #0x0]                   ; .protocol
0x05c828: bl   of_property_read_u32_index        ; 功率
0x05c80c: ldr  w9, [x19, #0x328]                 ; protocol_supported_type
```

### 6.7 重定位与符号证据索引

- 重定位类型分布（`.rela.text`，191,711 条）：`R_AARCH64_ADR_PREL_PG_HI21`(275) 68,367、`ADD_ABS_LO12_NC`(277) 53,716、`CALL26`(283) 47,933、`JUMP26`(282/285/286 等) 其余；字符串引用均为 275+277 成对出现，addend 即字符串在 `.rodata.str1.1` 的偏移。
- 关键函数符号：`oplus_pps_probe` 0xac080、`oplus_ufcs_probe` 0x66314、`oplus_cpa_probe` 0x5c274、`oplus_pps_curr_vote_callback` 0xb70c0、`oplus_pps_set_ic_pps_curr_vote` 0xb4e0c、`oplus_pps_pdo_set` 0xb5360、`oplus_chg_set_pps_config` 0x24c96c、`oplus_voocphy_parse_batt_curves` 0x2845dc。
- 原始产物：`raw/xref_fast.json`（属性→指令→函数）、`raw/trace_pps_probe.txt`、`raw/trace_ufcs_probe.txt`、`raw/trace_cpa_probe.txt`、`raw/disas_*.txt`、`raw/btf_key_structs.txt`、`raw/matrix.txt`。

---

**Phase 1 门禁**：本报告产出后**立即停止**，不进入 Phase 2，不编写任何 C/KO 代码；待架构端审查确认后再做 Go/No-Go 决策。
