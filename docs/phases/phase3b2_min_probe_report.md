# Phase 3-B2 最小单探针真机 5 轮加载/卸载验收报告

- 结论：**全部通过**。`pps55w_ro_min.ko`（206,768 字节，SHA-256 `b2696e4a3aac3f636da1e8ddc0be243fa103d17954a8ac5799e5c88c79a81eed`）在真机完成 7 次 `insmod`（用例 A + 用例 B + 5 轮循环）与 7 次 `rmmod`，全部 rc=0；`lsmod` 每轮清零；`dmesg` 增量 1,314 行中 `pps55w_ro_min` 日志 14 条（7 次注册 + 7 次卸载），**0 条** Oops/BUG/WARNING/Call trace/CFI failure/kCFI/KASAN/Unable to handle kernel/avc denied。
- 采样说明：手机当前经 PC USB 连接（非 PPS 充电态），`seen_cb=0`，因此本轮**未触发** `oplus_pps_curr_vote_callback`，`stat` 全为初始值（`pps_valid=0`、`vot_valid=0`）。按红线要求**未**写 `/proc/oplus-votable` 强行触发。
- 现场已清理：模块未加载、`/data/local/tmp/pps55w_ro_min.ko` 已删除、`/data/adb/service.d/` 未改动、`/data/adb/modules` 无相关条目、未刷机、未重启（本轮无崩溃）。

---

## 第 1 节：`.ko` 哈希与加载结果

| 项目 | 结果 |
| --- | --- |
| 本地 `poc_ro_min/pps55w_ro_min.ko` | 206,768 字节，SHA-256 `b2696e4a3aac3f636da1e8ddc0be243fa103d17954a8ac5799e5c88c79a81eed` |
| 推送后机端 `sha256sum` | `b2696e4a3aac3f636da1e8ddc0be243fa103d17954a8ac5799e5c88c79a81eed`（一致） |
| 机端路径 | `/data/local/tmp/pps55w_ro_min.ko` |
| `insmod` 结果 | **rc=0**（无 vermagic/CRC 报错；7 次加载全部 rc=0） |
| `lsmod` 在列 | 用例 A 期间命中 1 次（`pps55w_ro_min`）；`rmmod` 后 0 次 |
| `rmmod` 结果 | **rc=0**（7 次卸载全部 rc=0） |
| 设备稳定性 | 全程在线，无失联、无重启（`/proc/uptime` 连续） |

---

## 第 2 节：用例 A / 用例 B 的 `stat` 原始输出与解码

### 2.1 用例 A（正常模式）— `raw/p3b2_stat_normal.txt`

```
0 0 0 0 0
0
-1 0 0
0 0 0 0
0 0 0 0 0 0 0 0
0 0 0 0 0 0
0 -1 0 0 0 0
0
```

| 行 | 字段 | 值 | 说明 |
| --- | --- | --- | --- |
| 1 | `pps_valid vot_valid fp_ok fp_fail fp_bits` | `0 0 0 0 0` | 未触发回调，无快照 |
| 2 | `seen_cb` | `0` | `oplus_pps_curr_vote_callback` 未命中（非 PPS 充电态） |
| 3 | `votable_off cfg_off limits_off` | `-1 0 0` | 锚点未定位（未触发） |
| 4 | `config: vbus cur p75 p85` | `0 0 0 0` | 未采样 |
| 5 | `limits: temp_num normal over hw_vbat warm_vbat tmo ibat3 ibatp` | `0 0 0 0 0 0 0 0` | 未采样 |
| 6 | `high[6]` | `0 0 0 0 0 0` | 未采样 |
| 7 | `votable: n idx en val eff force` | `0 -1 0 0 0 0` | 未采样（`idx=-1` 为默认值） |
| 8 | `chip_lo12` | `0` | 未捕获 chip |

### 2.2 用例 B（`force_bad_fp=1`）— `raw/p3b2_stat_badfp.txt`

```
0 0 0 0 0
0
-1 0 0
0 0 0 0
0 0 0 0 0 0 0 0
0 0 0 0 0 0
0 -1 0 0 0 0
0
```

**断言**：`pps_valid == 0`、`fp_ok == 0` ✅（`seen_cb=0`，指纹门禁未被触发，`fp_fail` 保持 0；符合预期——负向门禁需在回调触发后才能验证，见第 5 节）。

---

## 第 3 节：连续 5 轮 `insmod`/`rmmod` 与 `dmesg` 增量审计

### 3.1 5 轮退出码表

| 轮次 | insmod rc | stat rc | rmmod rc | `lsmod` 残留 | stat 首行 |
| --- | --- | --- | --- | --- | --- |
| 1 | 0 | 0 | 0 | 0 | `0 0 0 0 0` |
| 2 | 0 | 0 | 0 | 0 | `0 0 0 0 0` |
| 3 | 0 | 0 | 0 | 0 | `0 0 0 0 0` |
| 4 | 0 | 0 | 0 | 0 | `0 0 0 0 0` |
| 5 | 0 | 0 | 0 | 0 | `0 0 0 0 0` |

（各轮 stat 落盘 `raw/p3b2_stat_round1..5.txt`，内容与用例 A 相同：未触发回调。）

### 3.2 `dmesg` 增量（`raw/dmesg_p3b2_after.txt`，基线 `raw/dmesg_p3b2_before.txt`）

```
baseline_lines 24022  after_lines 23712  matched_at 22397  increment_lines 1314
pps55w_ro_min lines in increment: 14
  [48124.291140] pps55w_ro_min: register cb_kp -> 0
  [48140.224102] pps55w_ro_min: unloaded
  [48147.083030] pps55w_ro_min: register cb_kp -> 0
  [48149.261387] pps55w_ro_min: unloaded
  [48153.839155] pps55w_ro_min: register cb_kp -> 0
  [48156.071006] pps55w_ro_min: unloaded
  [48156.211605] pps55w_ro_min: register cb_kp -> 0
  [48158.326995] pps55w_ro_min: unloaded
  [48158.436058] pps55w_ro_min: register cb_kp -> 0
  [48160.558854] pps55w_ro_min: unloaded
  [48160.683653] pps55w_ro_min: register cb_kp -> 0
  [48162.816548] pps55w_ro_min: unloaded
  [48162.925628] pps55w_ro_min: register cb_kp -> 0
  [48165.056231] pps55w_ro_min: unloaded
keyword Oops                     0
keyword BUG:                     0
keyword WARNING:                 0
keyword Call trace:              0
keyword CFI failure              0
keyword kCFI                     0
keyword KASAN                    0
keyword Unable to handle kernel  0
avc_denied_pps                   0
```

7 次注册全部返回 0（`register cb_kp -> 0`），7 次卸载均打印 `unloaded`，无任何异常/告警/CFI/avc 记录。

---

## 第 4 节：机端清理核验

| 核验项 | 结果 |
| --- | --- |
| `lsmod` 无 `pps55w_ro_min` | ✅（0 命中） |
| `/sys/module/pps55w_ro_min` | ✅ 不存在 |
| `/data/local/tmp/pps55w_ro_min.ko` | ✅ 已删除（`rm -f` rc=0，`ls` 报 No such file） |
| `/data/adb/service.d/` | ✅ 未改动（仅原有 `.nz_cleanup.sh`、`aco_battery_app.sh`） |
| `/data/adb/modules/` 无 `pps55w` 条目 | ✅ |
| 未刷机 / 未重启 | ✅ |
| 两个仓库未触碰 | ✅ |

---

## 第 5 节：结论与待补采项

1. **加载/卸载稳定性通过**：最小单探针在真机 7 次 `insmod` + 7 次 `rmmod` 全部成功，无内核异常，`struct module` ABI 修复（`cleanup_module=0x5b8`）经真机验证有效。
2. **未触发回调**：当前为 PC USB 连接（非 PPS 充电态），`seen_cb=0`，因此本轮只验证了「加载/卸载 + stat 可读」，**未验证**快照解析与 `force_bad_fp` 负向门禁。
3. **待补采**：需连接 PPS 充电器（或让设备进入 PPS 充电状态，使 `oplus_pps_curr_vote_callback` 被调用），届时 `seen_cb>0`、`pps_valid/vot_valid=1`，可核对 `cfg_off/limits_off`、`MAX_VOTER` 的 `enabled/value`、`effective_result`、`force_active` 以及 `force_bad_fp=1` 时 `pps_valid=0`、`fp_fail=1` 的负向断言。
4. 本轮未改源码、未重编、未进入 Phase 4。

**Phase 3-B2 门禁**：本轮到此停止，等审查后决定下一步（补采 PPS 快照 / 进入 Phase 4 评估）。
