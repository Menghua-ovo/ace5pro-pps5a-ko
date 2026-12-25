# 55W PPS 免改 DTBO 预研 —— 正式结项总报告

- 版本：v1.0（2026-12-25）
- 范围：一加 Ace 5 Pro（PKR110），内核 `6.6.118-android15-8-g9bc34d5b0c79-abogki537459655-4k`，GKI 6.6，KernelSU
- 结论一句话：**在原厂 3A DTBO、不刷机、不重启、不持久化的前提下，通过 25 项受控可逆写入，已把 PPS 充电能力拉到与 5A DTBO 等效的水平（请求 9740 mV / 5000 mA，电池端 −4313 mA / 38.27 W），全部 25/25 可逆还原、`MAX_VOTER` 归位 3000、`dmesg` 0 异常。**

---

## 第 1 节：项目目标与终局结论

### 1.1 目标

在**不改 DTBO、不刷机、零持久化**的条件下，验证「用户态无法解决的 3A DTBO 限流（`MAX_VOTER=3000` / `pps_strategy_normal_current=3000` / `high_current` 等）能否用内核只读探针 + 受控可逆写入在运行期临时放开」，并量化能到多少瓦。

### 1.2 终局实测（Phase 4-B5，原厂 3A DTBO，25% 电量，息屏长窗）

| 指标 | 数值 | 来源 |
| --- | --- | --- |
| 适配器 APDO 能力 | pdo[4] 5–11 V / 5 A、pdo[5] 5–20 V / 3.4 A | dmesg `oplus_pps_switch_check_work` |
| 最高 `set_pps_config` 请求 | **9740 mV / 5000 mA** | dmesg（6932.5 s） |
| 最负 `ibat now` | **−4313 mA** | dmesg（6933.9 s） |
| 电池端峰值（同采样点，双电芯 2S） | **2 × 4.452 V × 4.298 A = 38.27 W** | trace 22:27:52 |
| 适配器侧估算 | **≈ 42 W** | 9740 mV × 4313 mA ≈ 42.0 W |
| 写入/还原 | **25 / 25**，`restored_fail=0` | dmesg `restored_ok=25` |
| `MAX_VOTER` 归位 | **3000** | `PPS_CURR/status` |
| 内核异常 | **0**（Oops/BUG/WARNING/CFI/kCFI/KASAN/avc） | dmesg 8,733 行窗口 |
| 剩余天花板 | **`LIMIT_FCL_VOTER = 4250 mA`** | dmesg 6933.197 s |

### 1.3 终局判定

1. **可行性闭环**：25 项受控可逆写入在真机 4 轮实测（B2/B3/B4/B5）中 100% 可逆、零内核异常，证明「免改 DTBO 运行期解锁」路线成立。
2. **与 5A DTBO 的关系**：5A 实测 46 W；本轮 38.27 W（电池端）/ ≈42 W（适配器端），差距即 **`LIMIT_FCL_VOTER = 4250 mA`**（约 750 mA）。
3. **FCL 判定**：`LIMIT_FCL_VOTER` 由 `oplus_pps_monitor_work` 内联的 `oplus_pps_set_fcl_curr` 计算（`/100` 魔数 + 50% 因子 + 1000 下限钳位），数据来自电量计 `GAUGE_ITEM_VOL_FCL` / `fcl_support`，**3A 与 5A DTBO 共用**，不是 3A 独有属性 → **不可也不应绕过**。
4. **项目结论**：现有 25 项补丁已达成 5A DTBO 的**实质平替**；不建议为 FCL 增设第 26 项。

---

## 第 2 节：25 项可逆写入完整清单与安全红线

### 2.1 写入清单（`poc_rw/pps55w_rw_poc.c`）

| # | 目标（偏移/表达式） | 白名单（写前） | 新值 | 触发条件 |
| --- | --- | --- | --- | --- |
| 1 | `MAX_VOTER`：`votable+0x020+idx*0x18+4` | `==3000`、`en==1`、`idx<32` | 5000 | `pps_valid && vot_valid` |
| 1b | `config.curr_max_ma`：`chip+cfg_off+8` | `==3000` | 5000 | 同上 |
| 2 | `limits+0x8c..0xa0`（high0..2 / low2..0，6 项） | `∈[1000..5000]` | `[5000,4000,3000,4000,5000,5000]` | 仅 `cur<target` 抬升 |
| 2b | `limits+0x70`（normal_current） | `==3000` | 5000 | 默认 3A 必改 |
| 3 | `puc` 行 `rows+r*20+8`（11 行） | `vbus==11000`、`vbat∈[3800..4495]`、`ibus==3000` | `si≤3→5000`、`si==4→4000`、`si==5` 不改 | 仅 3A 基线（`is_3a`） |
| 4 | `limits+0xb4`（over） | `==3000` | 5000 | 仅 `patch_over_limits=1` |
| 4b | `limits+0xe0/0xe4`（ibat_over） | `==4400` | 6400 | 仅 `patch_over_limits=1` |
| 5 | CPA PPS 槽 `max_power_mw(+8)` / `max_power_dynamic(+0xc)` | `==33000` | 55000 | 仅 `patch_cpa=1`、`protocol==2` |

（`power_mw(+0x4)` 在协议 2 上恒为 0，PoC 明确不硬改。）

### 2.2 安全红线（永不触碰）

- `pps_full_normal_hw_vbat`（4540）、`pps_full_warm_vbat`（4130）、`pps_full_*_vbat` 全系；
- 温区温度门限（`batt_high_temp0..2`、`batt_low_temp0..2`，含 **`limits+0x88`**）；
- `pps_timeout_oplus/third`（14888）；
- **`LIMIT_FCL_VOTER`**（gauge FCL，4250）；
- 任何 `vbat` 截止电压字段。

### 2.3 机制层安全设计

- `dry_run` **默认 1**（零写入）；`force_bad_fp=1` 时 `fp_fail=1` 且 `writes` 恒为 0；
- 全文件仅 **2 处 `WRITE_ONCE`**（`patch_u32`、`rollback_all`）；
- `g_bak[256]` 备份表 + `smp_wmb()` + 回读校验；失败即 `rollback_all()` 逆序还原并 `aborted=1`；
- `module_exit` 先注销 kprobe 再 `rollback_all()`，打印 `restored_ok/restored_fail`；
- 外部符号严格守在 **GKI 6.6 11 符号白名单**内（无 `mutex_lock/kmalloc/workqueue/kallsyms_lookup_name/strncmp`）。

---

## 第 3 节：关键排障与架构资产沉淀

| 资产 | 内容 |
| --- | --- |
| **GKI 6.6 11 符号白名单 + 7 项 ABI 硬门禁** | `this_module=0x600`、`init_module=0x188`、`cleanup_module=0x5b8`、kCFI `0x36b1c5a6`、`.note.gnu.property=0x02000000`、`stack_canary=1568`、未定义符号全在白名单 + `__versions` 逐比特匹配 |
| **`struct module` ABI 断裂修复** | 早期崩溃根因：树 `.config` 缺 `CONFIG_DEBUG_INFO_BTF_MODULES` → `cleanup_module` 偏移 0x5a8 vs 设备 0x5b8；改用 `<gki66-kernel-tree>`（gki_defconfig + BTF 选项）重编后对齐 |
| **`mon_kp` 替换 `cb_kp`** | `vote()` 只在结果变化时回调，25% 电量三票恒 3000 导致 `seen_cb=0`；改用 `oplus_pps_monitor_work`（周期触发）后 `seen_cb=130` |
| **废除盲扫，改 `cfg_off==0x888` 直读 `chip+0xd0`** | 原 `find_pps_curr_votable()` 盲扫 `chip+0x000..0x200` 有 Data Abort 风险；改为先指纹（`cfg_off==0x888`）再 `rd64(chip+0xd0)` + 双票名校验（`MAX_VOTER`+`STEP_VOTER`） |
| **息屏长窗起流** | 亮屏负载拉低 `vbat` → `target_vbus=vbat+~230 mV` 贴着电池电压，电流为 0 → `curr_abnormal=4` → `PPS_IBAT_ABNOR_VOTER` 退出；改为息屏长窗（120 s）后电压爬到 9740 mV，`ibat` 转负 |
| **CPA 毫瓦指纹** | `protocol_prio_table` 的 `power_mw/max_power_mw` 是 DT 值 ×1000（mW）；指纹改用 `max_power_mw ∈ [1000..200000]` + `(supported>>proto)&1` |
| **`high[6]` 偏移修正** | `LIM_HIGH_CUR0` 从 0x88 改到 **0x8c**（0x88 是 `batt_low_temp0`） |
| **只读 stat 设计** | 0444 sysfs 参数，输出模式/计数/offsets/config/limits/high/votable/puc/cpa，单次 < 2048 字节 |

---

## 第 4 节：面向 V3.1 的可调策略接口草案

1. **SOC 分段曲线上限**：把当前硬编码 `si≤3→5000 / si==4→4000 / si==5→不改` 改为可配置数组 `seg_cap[6]`（module_param 数组，默认 `{5000,5000,5000,5000,4000,0}`），便于按电池老化/SOC 调参。
2. **温区电流表**：`limits+0x8c..0xa0` 的 6 项目标 `[5000,4000,3000,4000,5000,5000]` 提为 `module_param` 数组（默认同现值），支持按温区微调。
3. **亮屏 `LED_ON_VOTER` 可选开关**：本轮实测 `LED_ON_VOTER=4500` 会在 PPS 期间把 `effective` 压到 4500；V3.1 可加 `patch_led_on`（默认 0）决定是否纳入白名单（当前**不动**，因为 4500 不是实际瓶颈）。
4. **`cfg_off != 0x888` 收口点（当前未完全收口，V3.1 必做）**：`mon_pre` 先 `take_snap` 指纹，仅当 `cfg_off == CHIP_CFG_EXPECT (0x888)` 才读 `chip+0xd0` 并 `take_vot`；`cfg_off != 0x888` 时 `vot_valid` 保持 0 → `patch_pps` 不会执行（PPS 侧零写入）。**但当前 PoC 在该分支没有置 `fp_fail=1`**（`mon_pre` 只写了 `if (cfg_off == 0x888) { ... }`，缺 `else { g_snap.fp_fail = 1; }`），因此 `cpa_pre` 的 `patch_cpa_power` 仍会照常执行（CPA 侧最多 2 条写入，未随指纹失败一起拦截）。**V3.1 必做**：补 `else { g_snap.fp_fail = 1; }`，让 `patch_cpa_power` 的 `g_snap.fp_fail` 拦截生效，实现全模块零写入收口；同时建议把 `CHIP_CFG_EXPECT` 常量做成可配置（适配不同机型/内核）。
5. **全表核对结论对 V3.1 的影响**：5A 全表 156 行中，PoC 规则命中 9 行（3A 实测 11 行）；`si==5` 最高 2000、`vbat==4500` 最高 1666，均无需改；**唯一可评估项**是 `si==4` 的 `ibus==3500` 行是否抬到 4000（差 500 mA，且需先确认 3A 表是否存在 3500 行）——建议 V3.1 先采一次 3A 逐行曲线再决定是否放宽「只改 `==3000`」。
6. **不建议纳入**：`LIMIT_FCL_VOTER`（gauge FCL 保护）、`hw_vbat`/温区门限/timeout。

---

## 附：本阶段交付物索引

| 文件 | 说明 |
| --- | --- |
| `poc_rw/pps55w_rw_poc.c` / `Makefile` | 受控可逆写入 PoC（GPL-2.0，25 项写入，`dry_run` 默认 1） |
| `phase0_env_report.md` … `phase4b5_fcl_audit.md` | 各阶段审计/报告（共 20+ 份） |
| `phase4_full_curve_diff.md` | 3A vs 5A 全表核对（本轮） |
| `_REPO_ARCHIVE_PLAN.md` | 新仓库归档与脱敏方案（本轮） |

**结项门禁**：本报告为 55W PPS 预研线正式结项文档；后续如需建仓归档，见 `_REPO_ARCHIVE_PLAN.md`（待确认仓库名/可见性/清单后执行，本轮未做任何 Git 操作）。
