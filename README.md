# Ace 5 Pro (PKR110) 5A PPS 免改 DTBO —— 受控可逆写入 PoC

> 研究归档仓库（v0.4，2026-12-25）。**只做研究记录，不提供刷机包、不持久化、不改 DTBO。**

## 这是什么

一加 Ace 5 Pro（PKR110，GKI 6.6）出厂带的是 3A PPS DTBO（`MAX_VOTER=3000` 等限流）。本仓库是一个 **GPL-2.0 内核模块**，在**原厂 3A DTBO、不刷机、不重启、不持久化**的前提下，用 **2 个 kprobe + 25 项受控可逆写入**，把 PPS 充电相关的电流上限临时拉到与 5A DTBO 等效的水平，卸载即 100% 还原。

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
make -C src KDIR=/path/to/gki66-kernel-tree LLVM=1 modules
```

要求：
- GKI 6.6 内核树 + clang/LLD（LLVM=1），`CONFIG_DEBUG_INFO_BTF_MODULES=y`（决定 `struct module` 布局）；
- 外部符号必须落在 GKI 6.6 11 符号白名单内（`__stack_chk_fail`、`_printk`、`alt_cb_patch_nops`、`kstrtoint`、`memcpy`、`memset`、`module_layout`、`param_ops_bool`、`param_ops_int`、`register_kprobe`、`unregister_kprobe`）。

## 离线硬门禁

```bash
python3 scripts/verify_rw.py <path-to-pps55w_rw_poc.ko>
```

7 项断言：`this_module=0x600`、`init_module=0x188`、`cleanup_module=0x5b8`、kCFI `0x36b1c5a6`、`.note.gnu.property=0x02000000`、`stack_canary=1568`、未定义符号全在白名单 + `__versions` 逐比特匹配。

## 仓库结构

```
src/        受控可逆写入 PoC（pps55w_rw_poc.c + Makefile + host mock 头）
legacy/     历史只读探针（poc_ro_min / poc_ro_full / poc_ro，仅 .c + Makefile + mock）
scripts/    离线门禁与分析脚本（verify_rw.py、puc_table_audit.py、trace 分析等）
docs/       结项报告与核心阶段报告；docs/phases/ 为其余阶段报告
```

## 免责声明

- 本项目仅供个人研究与学习，**不构成对任何设备的改装建议**；修改充电参数有损坏电池/硬件的风险，使用后果自负。
- 与 OnePlus / OPPO 官方无关；仓库中**不包含**任何厂商闭源二进制、完整 DT/DTBO 或真机日志。
- 许可证：**GPL-2.0**（见 `LICENSE`）。
