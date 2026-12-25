# Phase 4-B1 5A DTBO 下 `dry_run=1` 零写入验收报告（CPA 毫瓦指纹 + 幂等断言）

- 结论：**全部断言通过**。5A DTBO 下 `dry_run=1` 加载：`plan_writes=0`、`writes=0`、`bak_n=0`、`aborted=0`（纯幂等、零误改）；`pps_valid=1`、`vot_valid=1`、**`cpa_valid=1`**（修正后的 CPA 毫瓦指纹通过，5 条表项全部采到）；`high[6]` 已按 `0x8c` 对齐（首项 5000）；`dmesg` 0 异常；现场已清理。
- `.ko`：`poc_rw/pps55w_rw_poc.ko`，242,032 字节，SHA-256 `195c042ee92720fabadbb7f2439841c2c763f53467a9f25f604cf33009907741`（本地/机端一致）。
- 全程 `dry_run=1`（未传 `dry_run=0`）、未刷机、未切 DTBO、未重启、未碰业务仓库。

---

## 第 1 节：`stat` 原始输出（`raw/p4b1_stat_5a_pps_dry.txt`）

```
1 0 1 0 0 0 0 0
1 1 1 1 0 12
5 113
208 2184 2360
11000 5000 0 0
7 5000 5000 4540 4130 14888 6400 6400
5000 4000 3000 4000 5000 5000
32 0 1 5000 4500 0
1 6 0 0
1:11000/4470/5000 1:11000/4465/5000 1:11000/4470/5000 1:11000/4470/5000 1:11000/4470/4500 1:11000/4465/4500
1 5
4/0/100000/100000 3/0/100000/100000 2/0/55000/55000 1/18000/18000/18000 5/18000/18000/18000
128 128
```

---

## 第 2 节：逐字段解码与断言

### 2.1 模式与安全计数（第 1 行 `1 0 1 0 0 0 0 0`）

| 字段 | 值 | 断言 |
| --- | --- | --- |
| `dry_run` | 1 | ✅ |
| `force_bad_fp` | 0 | ✅ |
| `patch_cpa` | 1 | ✅ |
| `patch_over_limits` | 0 | ✅ |
| `aborted` | 0 | ✅ |
| **`plan_writes`** | **0** | ✅ 5A 下纯幂等，无拟改项 |
| **`writes`** | **0** | ✅ 零写入 |
| **`bak_n`** | **0** | ✅ 无备份条目（未写） |

### 2.2 快照状态（第 2–3 行 `1 1 1 1 0 12` / `5 113`）

| 字段 | 值 | 说明 |
| --- | --- | --- |
| `pps_valid` | 1 | ✅ PPS 快照成功 |
| `vot_valid` | 1 | ✅ votable 快照成功 |
| **`cpa_valid`** | **1** | ✅ 修正后的 CPA 指纹通过 |
| `fp_ok` / `fp_fail` / `fp_bits` | 1 / 0 / 12 | 指纹 12 项命中 |
| `seen_cb` / `seen_cpa` | 5 / 113 | 回调 5 次、CPA 入口 113 次，0 异常 |

### 2.3 偏移与 config/limits（第 4–6 行）

| 字段 | 值 |
| --- | --- |
| `votable_off` / `cfg_off` / `limits_off` | 208 (0xd0) / 2184 (0x888) / 2360 (0x938) |
| `config: vbus cur p75 p85` | 11000 / 5000 / 0 / 0 |
| `limits: temp_num normal over hw_vbat warm_vbat tmo ibat3 ibatp` | 7 / 5000 / 5000 / 4540 / 4130 / 14888 / 6400 / 6400 |

### 2.4 `high[6]`（第 7 行 `5000 4000 3000 4000 5000 5000`）

按 `LIM_HIGH_CUR0=0x8c` 对齐后：

| 索引 | 字段 | 值 |
| --- | --- | --- |
| 0 | `high_current0` | **5000** |
| 1 | `high_current1` | 4000 |
| 2 | `high_current2` | 3000 |
| 3 | `low_current2` | 4000 |
| 4 | `low_current1` | 5000 |
| 5 | `low_current0` | 5000 |

✅ 首项为 5000（不再是 `batt_low_temp0=400`），与 5A DTBO 一致。

### 2.5 `votable`（第 8 行 `32 0 1 5000 4500 0`）

`num_votes=32`、`MAX_VOTER idx=0 / en=1 / val=5000`、`effective_result=4500`、`force_active=0`。

### 2.6 `puc`（第 9–10 行 `1 6 0 0` + 6 段采样）

- `puc_ok=1`、`puc_n=6`；
- `puc rows=0 / hit=0`：`patch_pps()` 在 5A 下 `is_3a=0` 提前返回，**未执行 3A 分支里的 6×6 行扫描**（符合设计，5A 下不扫描、不改）；
- `g_soc_sample`（每 SOC 段所有合法槽位中首行 `ibus` 最大且 `vbus==11000` 者）：

| SOC 段 | 采样（`ok:vbus/vbat/ibus`） |
| --- | --- |
| 0 (range_min) | `1:11000/4470/5000` |
| 1 (range_low) | `1:11000/4465/5000` |
| 2 (range_mid_low) | `1:11000/4470/5000` |
| 3 (range_mid) | `1:11000/4470/5000` |
| 4 (range_mid_high) | `1:11000/4470/4500` |
| 5 (range_high) | `1:11000/4465/4500` |

（每段最大首行 `ibus` 为 5000 或 4500，`vbat` 4465–4470 mV，`vbus` 11000 mV。）

### 2.7 CPA 表（第 11–12 行 `1 5` + 5 条 `proto/pow/maxpow/dynpow`）

| 槽位 | `protocol` | `power_mw` (+0x4) | `max_power_mw` (+0x8) | `max_power_dynamic` (+0xc) |
| --- | --- | --- | --- | --- |
| 0 | 4 (PD) | 0 | 100000 | 100000 |
| 1 | 3 (UFCS) | 0 | 100000 | 100000 |
| 2 | **2 (PPS)** | 0 | **55000** | **55000** |
| 3 | 1 (VOOC) | 18000 | 18000 | 18000 |
| 4 | 5 (PD_SVOOC) | 18000 | 18000 | 18000 |

- ✅ `cpa_valid=1`，5 条表项全部采到；
- `power_mw` 对协议 4/3/2 为 0（驱动只对 `(1<<protocol)&0x23` 的协议写 `power_mw`，即协议 1、5），**`max_power_mw`/`max_power_dynamic` 才是全量**；
- PPS 槽 `max_power_mw=55000`（5A 已是 55W）→ `patch_cpa` 的 `33000→55000` 条件不满足，`plan_writes` 保持 0（幂等）；
- `chip_lo12=128`、`cpa_lo12=128`（仅低位掩码，未暴露完整地址）。

---

## 第 3 节：`dmesg` 增量审计（`raw/dmesg_p4b1_after.txt`）

```
baseline_lines 18991 after_lines 18987 matched_at 13147 increment_lines 5839
pps55w_rw lines in increment: 10
  [50538.385450] pps55w_rw: register cb_kp -> 0
  [50538.387364] pps55w_rw: register cpa_kp -> 0
  [50538.387370] pps55w_rw: mode dry_run=1 force_bad_fp=0 patch_cpa=1 patch_over=0
  [50552.340954] pps55w_rw: unloaded, restored_ok=0 restored_fail=0
  [50560.155178] pps55w_rw: register cb_kp -> 0
  [50560.156852] pps55w_rw: register cpa_kp -> 0
  [50560.156854] pps55w_rw: mode dry_run=1 force_bad_fp=0 patch_cpa=1 patch_over=0
  [50606.965001] pps55w_rw: pps snapshot taken
  [50606.965004] pps55w_rw: vot snapshot taken
  [50657.140840] pps55w_rw: unloaded, restored_ok=0 restored_fail=0
keyword Oops / BUG: / WARNING: / Call trace: / CFI failure / kCFI / KASAN / Unable to handle kernel   全部 0
avc_denied_module 0
```

- 10 条模块日志 = 2 次加载（cb+cpa+mode 各 3 条）+ 2 次 `snapshot taken`（pps/vot）+ 2 次 `unloaded, restored_ok=0 restored_fail=0`；
- **`restored_ok=0 restored_fail=0`**：未写过任何内存，卸载无还原动作，符合 dry_run 预期；
- 0 条异常/告警/CFI/avc。

---

## 第 4 节：清理核验

| 项 | 结果 |
| --- | --- |
| `lsmod` 无 `pps55w_rw_poc` | ✅ |
| `/sys/module/pps55w_rw_poc` | ✅ 不存在 |
| `/data/local/tmp/pps55w_rw_poc.ko` | ✅ 已删除（`rm -f` rc=0，`ls` 报 No such file） |
| `/data/adb/service.d/` | ✅ 未改动（仅原有 2 个文件） |
| 未刷机 / 未切 DTBO / 未重启 | ✅ |

---

## 第 5 节：结论

1. 5A DTBO 下 `dry_run=1` **完全幂等**：`plan_writes=0 / writes=0 / bak_n=0`，证明 `is_3a` 门控与 `==3000` 白名单在 5A 基线上零误改。
2. **CPA 毫瓦指纹修正生效**：`cpa_valid=1`，5 条表项 `max_power_mw` 与 `power_mw` 语义与离线分析一致（`power_mw` 仅协议 1/5 非零）。
3. `high[6]` 已对齐 `0x8c`（首项 5000），`g_soc_sample` 6 段最大 `ibus` 首行采到（5000/4500）。
4. 零异常、现场干净；本轮到此停止，等你审查后再决定切回原厂 3A DTBO 执行 Phase 4-B2（真正免改 DTBO 55W 解锁实测）。
