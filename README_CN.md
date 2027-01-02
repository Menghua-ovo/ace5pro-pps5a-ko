<div align="center">

<h1>Ace 5 Pro (PKR110) 5A PPS 免改 DTBO PoC</h1>

<p><b><a href="README.md">English</a> · 简体中文</b></p>

<p><b>Menghua-ovo · 一加 Ace 5 Pro 原厂 3A DTBO 受控可逆内核写入研究存档（v0.4 · 研究归档 / 停止更新）</b></p>

<p>在原厂 3A DTBO、不刷机、不重启、不持久化的前提下，通过 2 个 kprobe 与 25 项受控可逆写入验证免改 DTBO 解锁 5A PPS 充电机理；仅作研究记录，不提供刷机包。</p>

<!-- 第一排：项目状态与环境徽章 -->
<p>
  <img src="https://img.shields.io/badge/Status-Research%20Archive%20%C2%B7%20%E7%A0%94%E7%A9%B6%E5%BD%92%E6%A1%A3%E5%81%9C%E6%9B%B4-6e7681?style=flat-square" alt="Research Archive" />
  <img src="https://img.shields.io/badge/Device-OnePlus%20Ace%205%20Pro-eb0028?style=flat-square&logo=oneplus&logoColor=white" alt="Device" />
  <img src="https://img.shields.io/badge/Kernel-GKI%206.6.118-FCC624?style=flat-square&logo=linux&logoColor=black" alt="GKI 6.6.118" />
  <a href="https://github.com/Menghua-ovo/ace5pro-pps5a-ko/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Menghua-ovo/ace5pro-pps5a-ko?style=flat-square&label=License&color=0969da" alt="License" /></a>
</p>

<!-- 第二排：主仓跳转与社区交流 -->
<p>
  <a href="https://github.com/Menghua-ovo/menghua-tempo"><img src="https://img.shields.io/badge/%E6%97%A5%E5%B8%B8%E4%BD%BF%E7%94%A8%E8%AF%B7%E7%94%A8-%E6%A2%A6%E5%8D%8E%E8%90%A4%E5%BE%8B%20Menghua%20Tempo-0f9d8a?style=flat-square&logo=github&logoColor=white" alt="梦华萤律 Menghua Tempo" /></a>
  <a href="https://qm.qq.com/q/8QIkbbEARG"><img src="https://img.shields.io/badge/%E6%A2%A6%E5%8D%8E%E8%90%A4%E5%BE%8B%C2%B7%E7%8E%A9%E6%9C%BA%E4%BA%A4%E6%B5%81%E7%BE%A4-1139289736-12B7F5?style=flat-square&logo=qq&logoColor=white" alt="QQ 群：梦华萤律 · 玩机开源交流群（1139289736）" /></a>
</p>

<!-- 页内快速导航 -->
<p>
  <a href="#这是什么">这是什么</a> ·
  <a href="#技术演进对比">技术演进对比</a> ·
  <a href="#架构局限说明">架构局限说明</a> ·
  <a href="#构建">构建</a> ·
  <a href="#离线硬门禁">离线硬门禁</a> ·
  <a href="#关联项目">关联项目</a> ·
  <a href="https://github.com/Menghua-ovo/menghua-tempo">前往梦华萤律主仓</a>
</p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/wing-divider-dark.svg" />
    <img src="docs/images/wing-divider-light.svg" width="100%" alt="" />
  </picture>
</p>

</div>

> [!WARNING]
> **⚠️ 本仓库已归档（停止更新 · 仅作研究记录保留）**
>
> **日常免改 DTBO 使用 55W PPS，请直接使用主力模块 [`梦华萤律（Menghua-ovo/menghua-tempo）`](https://github.com/Menghua-ovo/menghua-tempo)（原「梦华 Ace 5 Pro 工具箱」，已默认开启免改 DTBO 5A PPS 自动适配）**：本仓库已先期独立跑通原厂 3A DTBO 免改 DTBO 解锁 5A PPS 的受控可逆写入方案并取得实测成果（电池端 **38.27 W**、25/25 项完整还原）；此后上游 `op13-cvchg v2.5.0+` 推出了动态指令反解 + 单点 OCP 对齐的新方案（Hook G），为避免与上游内核模块产生双实现分叉和后续兼容性问题，主力模块 **梦华萤律** 沿用上游统一方案（在 PKR110 上实测峰值 **44.40 W / `ibat=5042 mA`**，释放原子归位 `4400 mA`，0 FAILSAFE / 0 canary）。本仓库（v0.4，2026-12-25）**仅作前期独立研究成果与机理归档保留**，不提供刷机包、不持久化、不改 DTBO。

> [!CAUTION]
> **共存红线：严禁与 [`梦华萤律（Menghua-ovo/menghua-tempo）`](https://github.com/Menghua-ovo/menghua-tempo) 或上游 `op13-cvchg` 同时加载！** 两边内核模块均会操作同一厂商驱动数据结构，同时挂载将导致：
> 1. 双 kprobe 并发操作 `puc` 曲线表且缺少公共锁；
> 2. 本仓库对 `LIM_IBAT_OPLUS (+0xe4)` 的写入会直接触发 `cvchg.ko` 的邻域金丝雀熔断；
> 3. 后加载方会误存已被先加载方改写过的脏原值，导致卸载还原错乱。

## 这是什么

一加 Ace 5 Pro（PKR110，内核 `6.6.118` / GKI 6.6）出厂带的是 3A PPS DTBO（`MAX_VOTER=3000` 等限流）。本仓库是一个 **GPL-2.0 内核模块**，在**原厂 3A DTBO、不刷机、不重启、不持久化**的前提下，用 **2 个 kprobe + 25 项受控可逆写入**，把 PPS 充电相关的电流上限临时拉到与 5A DTBO 等效的水平，卸载即 100% 还原。

## 技术演进对比

| 维度 | 本仓库 PoC（v0.4 · 研究归档停更） | 梦华萤律 `Menghua-ovo/menghua-tempo`（Hook G） |
| :--- | :--- | :--- |
| **定位方式** | 固定结构偏移（强绑定 `6.6.118`） | ARM64 指令反解动态扫描（零硬编码偏移） |
| **写入面** | 25 项写入（含 votable / limits / puc / CPA） | 单点电芯 OCP 对齐（`pps_ibat_over_third` 4400→6400 mA） |
| **完整性保护** | 加载前静态指纹校验 | 值域校验 + 邻域金丝雀实时巡检（`canary=0`） |
| **PKR110 原厂 3A DTBO 实测峰值** | 电池端 **38.27 W**（`ibat=-4313 mA`） | 电池端 **44.40 W**（`ibat=5042 mA`） |
| **释放 / 卸载还原** | 25/25 项还原，`MAX_VOTER` 归位 3000 | 原子写回 `4400 mA`，0 FAILSAFE / 0 canary |
| **使用建议** | 仅用于驱动机理学习与研究复盘 | **日常免改 DTBO 首选**（已集成至 `menghua-tempo`） |

## 架构局限说明

作为早期独立验证性质的研究归档，本仓库 PoC 虽已在 `6.6.118` 真机上跑通受控可逆写入，但存在以下 4 项已知架构局限；同时考虑到上游 `op13-cvchg v2.5.0` 已合入统一方案，为防止兼容性与维护分叉，主力工具箱 `V3.0.1+` 已改为沿用上游方案，本仓库**不建议用于日常常驻**：

1. **前置固定偏移强绑定 `6.6.118`**：`chip = work - 0x190`、`chip+0xd0/+0x7f0`、`mms+0x1e0/+0x328` 写死于实测固件布局，跨 OTA 若结构体发生挪位，会在指纹校验前解引用错位内存。
2. **无锁直写 votable 槽位竞态**：直写 `votable+0x020+idx*0x18+4` 绕过了原厂 `vote_lock` 与重算流程，与并发 `vote()` 存在竞态，且需依赖外部触发重算才能生效。
3. **写入面偏宽（含 `+0xe4`）**：25 项写入跨 OTA 排障成本较高；其中 `LIM_IBAT_OPLUS (+0xe4)` 在第三方 PPS 路径中用不到，改写不仅波及原厂头路径，还会直接触发 `cvchg.ko` 的邻域金丝雀告警。
4. **参数权限与一次性锁存语义不一致**：`dry_run` / `patch_cpa` / `patch_over_limits` 声明为 `0644`（看似运行期可调），但 `mon_pre` / `cpa_pre` 首次命中即锁死 `g_pps_done` / `g_cpa_done`，运行期改写 sysfs 不会补写或回滚（更严谨应为 `0444` 加载期参数或补齐 `.set` 回调，且锁外快路径读取 `g_pps_done` / `fp_fail` 需配合 `READ_ONCE` / `smp_load_acquire`）。

## 实测结论（Phase 4-B5，原厂 3A DTBO，25% 电量，息屏 120 s）

| 指标 | 数值 |
| --- | --- |
| 适配器 APDO | pdo[4] 5–11 V / 5 A、pdo[5] 5–20 V / 3.4 A |
| 最高 `set_pps_config` 请求 | **9740 mV / 5000 mA** |
| 最负 `ibat now` | **−4313 mA** |
| 电池端峰值（同采样点，2S） | **2 × 4.452 V × 4.298 A = 38.27 W** |
| 适配器侧估算 | **≈ 42 W** |
| 写入 / 还原 | **25 / 25**，`restored_fail=0`，`MAX_VOTER` 归位 **3000** |
| 内核异常 | **0**（Oops/BUG/WARNING/CFI/kCFI/KASAN/avc） |
| 剩余天花板 | `LIMIT_FCL_VOTER = 4250 mA`（gauge FCL 保护，3A/5A 共用） |

## 25 项写入清单（`src/pps55w_rw_poc.c`）

| # | 目标 | 白名单 | 新值 |
| --- | --- | --- | --- |
| 1 | `MAX_VOTER`：`votable+0x020+idx*0x18+4` | `==3000`、`en==1` | 5000 |
| 1b | `config.curr_max_ma`：`chip+cfg_off+8` | `==3000` | 5000 |
| 2 | `limits+0x8c..0xa0`（high0..2 / low2..0，6 项） | `∈[1000..5000]` | `[5000,4000,3000,4000,5000,5000]` |
| 2b | `limits+0x70`（normal_current） | `==3000` | 5000 |
| 3 | `puc` 曲线行（11 行） | `vbus==11000`、`vbat∈[3800..4495]`、`ibus==3000` | `si≤3→5000`、`si==4→4000`、`si==5` 不改 |
| 4 | `limits+0xb4`（over） | `==3000` | 5000（仅 `patch_over_limits=1`） |
| 4b | `limits+0xe0/0xe4`（ibat_over） | `==4400` | 6400（仅 `patch_over_limits=1`） |
| 5 | CPA PPS 槽 `max_power_mw(+8)` / `max_power_dynamic(+0xc)` | `==33000` | 55000（仅 `patch_cpa=1`） |

## 安全红线（永不触碰）

- `pps_full_normal_hw_vbat`（4540）、`pps_full_warm_vbat`（4130）等 `full_*_vbat` 全系；
- 温区温度门限（`batt_high_temp0..2` / `batt_low_temp0..2`，含 `limits+0x88`）；
- `pps_timeout_oplus/third`（14888）；
- **`LIMIT_FCL_VOTER`**（gauge FCL 保护，4250 mA，3A/5A 共用）。

## 模块参数（全部 0644）

| 参数 | 默认 | 含义 |
| --- | --- | --- |
| `dry_run` | **1** | 1 = 只读统计 `plan_writes`，绝不写内存；0 = 执行受控写入 |
| `force_bad_fp` | 0 | 1 = 模拟 OTA 漂移（`cfg_off+4`），指纹失败、`writes` 恒 0 |
| `patch_cpa` | 1 | 是否修补 CPA PPS 功率 33000→55000 |
| `patch_over_limits` | 0 | 是否同时改 `over_high_or_low`（3000→5000）与 `ibat_over`（4400→6400） |

## 构建

```bash
# 需要一个与设备同源的 GKI 6.6 内核树（含 CONFIG_DEBUG_INFO_BTF_MODULES=y）
make -C src KDIR=/path/to/gki66-kernel-tree
```

要求：
- GKI 6.6 内核树 + clang/LLD（LLVM=1），`CONFIG_DEBUG_INFO_BTF_MODULES=y`（决定 `struct module` 布局）；
- 外部符号必须落在 GKI 6.6 11 符号白名单内（`__stack_chk_fail`、`_printk`、`alt_cb_patch_nops`、`kstrtoint`、`memcpy`、`memset`、`module_layout`、`param_ops_bool`、`param_ops_int`、`register_kprobe`、`unregister_kprobe`）。

## 离线硬门禁

```bash
# 先按脚本顶部把 KO / CMD / SRC 的 <data-dir> 换成实际路径（SRC 指向 src/pps55w_rw_poc.c）
python3 scripts/verify_rw.py
```

7 项断言：`this_module=0x600`、`init_module=0x188`、`cleanup_module=0x5b8`、kCFI `0x36b1c5a6`、`.note.gnu.property=0x02000000`、`stack_canary=1568`、未定义符号全在白名单 + `__versions` 逐比特匹配。

## 仓库结构

```
src/        受控可逆写入 PoC（pps55w_rw_poc.c + Makefile + host mock 头）
legacy/     历史只读探针（poc_ro_min / poc_ro_full / poc_ro，仅 .c + Makefile + mock）
scripts/    离线门禁与分析脚本（verify_rw.py、puc_table_audit.py、trace 分析等）
docs/       结项报告与核心阶段报告；docs/phases/ 为其余阶段报告
```

<div align="center">
<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/wing-divider-dark.svg" />
    <img src="docs/images/wing-divider-light.svg" width="100%" alt="" />
  </picture>
</p>
<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/tempo-eco-badge-dark.svg" />
    <img src="docs/images/tempo-eco-badge-light.svg" height="28" alt="梦华萤律生态 · 早期机理研究归档" />
  </picture>
</p>
</div>

## 关联项目

生态开源仓库分工一览（选谁不踩坑）：

| 仓库 | 定位与适用范围 | 说明 / 协作与互斥规则 |
| :--- | :--- | :--- |
| [**`menghua-tempo`**](https://github.com/Menghua-ovo/menghua-tempo) | **综合主力入口** · 梦华萤律 | **梦华萤律**（原梦华 Ace 5 Pro 工具箱）：欧加系充电管理与系统调校模块（**一加 Ace 5 Pro 深度定制**）；Rust 静态主控 + 5-KMI `cvchg.ko` + `5+20` 页 WebUI 与「萤律」APK，默认开启免改 DTBO 55W PPS（Hook G 自动适配） |
| [**`ace5pro-dtbo-tweaker`**](https://github.com/Menghua-ovo/ace5pro-dtbo-tweaker) | **离线分区工具** · 萤律 DTBO（仅 `PKR110`） | **萤律 DTBO**：硬件级修改 Ace 5 Pro DTBO 解锁满血 5A PPS、公版 UFCS 7A、SuperVOOC 阶梯与双模式刷新率超频（标准 ≤144Hz 免守护 / 超限 AD296 真物理 218Hz），免禁 AVB。**与主仓双向协同**；**刷后严禁回锁 BL** |
| [**`ace5pro-lz4kds-zram`**](https://github.com/Menghua-ovo/ace5pro-lz4kds-zram) | **独立 ZRAM 侧载仓** · `v1.1.1`（仅 `PKR110`） | 纯源码 CI 编译 GPL-2.0 `LZ4KDS + SDDC` KSU `preinit` 模块（ColorOS 15/16/17 双变体 CRC 自动选包）；面向**只需轻量独立 ZRAM 压缩**的 Ace 5 Pro 用户，与梦华萤律内置单开关 **二选一（`rc=7` 自动让渡）** |
| [**`ace5pro-pps5a-ko`**](https://github.com/Menghua-ovo/ace5pro-pps5a-ko)（本仓） | **研究归档**（停更 · `v0.4`） | 原厂 3A DTBO 免改分区 5A PPS 早期 25 项可逆写入 PoC 实证归档（日常请直接用梦华萤律 Hook G）；**严禁与梦华萤律 `cvchg.ko` 或上游 `op13-cvchg` 同时加载** |
| [`Ace5Pro-Touch-Module`](https://github.com/Menghua-ovo/Ace5Pro-Touch-Module) | **历史归档**（停更 · `V1.1.1`） | 早期独立触控采样率模块，功能已并入 `menghua-tempo` |
| [`ace5pro-dtbo-charging-tweaker`](https://github.com/Menghua-ovo/ace5pro-dtbo-charging-tweaker) | **历史归档**（停更 · `v1.0.0`） | 早期仅充电 DTBO 修改工具，已由 **萤律 DTBO**（`ace5pro-dtbo-tweaker`）取代 |

## 适用边界与风险

- **仅适用于**一加 Ace 5 Pro（PKR110）原厂 GKI 6.6.118 内核（`6.6.118-android15-8-g9bc34d5b0c79-abogki537459655-4k`）；其他机型、其他内核版本（含同机型 OTA 后的新内核）均**未验证**。
- 模块依赖固定结构偏移、GKI 6.6 符号白名单与 kCFI/ABI 门禁；跨机型或跨内核加载可能导致内核崩溃、数据丢失或硬件损坏。
- 即使同机型同内核，OTA 或不同 DTBO 版本也可能使指纹校验失败；此时模块中止写入（`writes=0`）。
- 默认 `dry_run=1` 只读，只有显式 `dry_run=0` 才执行写入；卸载即回滚。

## 致谢与交流

- **上游致谢**：感谢上游项目 [`aapplle/op13-cvchg`](https://github.com/aapplle/op13-cvchg) 及其作者 **枫落1911** 在内核实现评审与问题指正上提供的支持与帮助。
- **开发与维护**：GitHub [**@Menghua-ovo**](https://github.com/Menghua-ovo) / 酷安 [**@使一颗心免于哀伤_**](https://www.coolapk.com/u/2890594)。
- **开源玩机交流群**：QQ 群 [**梦华萤律 · 玩机开源交流群（Project MHT）**](https://qm.qq.com/q/8QIkbbEARG)（群号 `1139289736`）— 梦华个人多项目综合交流群，群文件已按机型独立分区。

## 免责声明

- 本项目仅供个人研究与学习，**不构成对任何设备的改装建议**；修改充电参数有损坏电池/硬件的风险，使用后果自负。
- 与 OnePlus / OPPO 官方无关；仓库中**不包含**任何厂商闭源二进制或完整 DT/DTBO；`docs/` 仅保留脱敏后的少量 dmesg 片段，`raw/` 原始日志未入库。
- 许可证：**GPL-2.0**（见 [LICENSE](LICENSE)）。
