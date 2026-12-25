# Phase 3-B 真机只读探针验收报告（**熔断**：首次 insmod 后内核崩溃重启）

- 结论：**测试在用例 A 首次 `insmod` 后立即熔断**。`insmod` 返回 0，约 3 秒后设备失联；重连后 `/proc/last_boot_reason` 记录 **`kernel crash Minidump [2026-12-25 03:09:38]`**，`ro.boot.bootreason=reboot`。按红线要求，未再重试，未执行用例 B 与 5 轮压测，已清理现场。
- 未取得任何 `stat` 快照（设备在读取前已离线）；崩溃那一轮的 dmesg 不可得（pstore 为空、无 last_kmsg、ramdump 目录为空）。
- 现场已还原：模块未加载、`/data/local/tmp/pps55w_ro_probe.ko` 已删除、`/data/adb/service.d/` 未改动、两个仓库未触碰。

---

## 第 1 节：`.ko` 哈希与加载结果

| 项目 | 结果 |
| --- | --- |
| 本地 `poc_ro/pps55w_ro_probe.ko` | 229,680 字节，SHA-256 `7e0f6494261118a24054c4b07e9ff0741047eb484cbbd9206308fba80cbe36c6` |
| 推送后机端 `sha256sum` | `7e0f6494261118a24054c4b07e9ff0741047eb484cbbd9206308fba80cbe36c6`（一致） |
| 机端路径 | `/data/local/tmp/pps55w_ro_probe.ko`（shell:shell，229,680 字节） |
| `insmod` 返回码 | **0**（无 `vermagic`/CRC 报错；模块 vermagic `6.6.118-4k` 与设备 `6.6.118-android15-8-g9bc34d5b0c79-abogki537459655-4k` 不同，但加载器未拒绝） |
| 加载后状态 | 约 3 秒后 `adb` 报 `no devices/emulators found`；重连后 `lsmod` 无 `pps55w_ro_probe`、`/sys/module/pps55w_ro_probe` 不存在 |
| 崩溃证据 | `/proc/last_boot_reason` = `kernel crash Minidump [2026-12-25 03:09:38]`；`ro.boot.bootreason` = `reboot`；dropbox `SYSTEM_BOOT@1798139386920.txt`（03:09） |
| 崩溃日志可得性 | `/sys/fs/pstore` 为空；无 `/proc/last_kmsg`；`/data/ramdump`、`/data/vendor/ramdump` 为空 → **崩溃栈不可得** |

时间线（本地时钟）：

```
03:08:5x  insmod 返回 0
03:09:0x  adb 读取 stat 失败（no devices/emulators found）
03:09:38  /proc/last_boot_reason: kernel crash Minidump
03:09:4x  设备重新上线，/proc/uptime = 46.38s
```

---

## 第 2 节：用例 A / 用例 B 的 `stat` 输出与逐字段解码

| 用例 | 是否执行 | 结果 |
| --- | --- | --- |
| A（正常加载 + 采样） | **已执行 `insmod`（rc=0），未取得 `stat`** | `raw/p3b_stat_normal.txt` 为 0 字节（读取时设备已离线） |
| B（`force_bad_fp=1` 负向指纹） | **未执行（熔断）** | — |

**未取得 `stat` 的任何字段**，因此无法给出逐字段解码表。`raw/p3b_stat_normal.txt` 为空文件；`raw/dmesg_p3b_before.txt` 为加载前基线（2,129,231 字节）；`raw/dmesg_p3b_after.txt` 为重启后的新 boot 日志（2,147,463 字节，其中 `pps55w_ro` 命中 0 行）。

---

## 第 3 节：5 轮 `insmod`/`rmmod` 与 `dmesg` 增量安全扫描

**未执行**（熔断）。已完成的部分：

| 项目 | 结果 |
| --- | --- |
| 第 1 轮 `insmod` | rc=0，随后内核崩溃重启 |
| 第 1 轮 `rmmod` | 未执行（设备已离线） |
| 第 2–5 轮 | 未执行 |
| 崩溃轮 dmesg 增量 | **不可得**（pstore 空、无 last_kmsg、ramdump 空） |
| 新 boot dmesg 中 `pps55w_ro` 日志 | 0 行 |
| 异常关键词扫描（新 boot dmesg） | 无 `pps55w_ro` 相关 `Oops/BUG/WARNING/CFI failure/kCFI/KASAN/avc denied`（崩溃轮无法扫描） |

---

## 第 4 节：机端清理核验与后续建议

| 核验项 | 结果 |
| --- | --- |
| `lsmod` 无 `pps55w_ro_probe` | ✅ |
| `/sys/module/pps55w_ro_probe` | ✅ 不存在 |
| `/data/local/tmp/pps55w_ro_probe.ko` | ✅ 已删除（`rm -f` rc=0，`ls` 报 No such file） |
| `/data/adb/service.d/` | ✅ 未改动（仅原有 `.nz_cleanup.sh`、`aco_battery_app.sh`） |
| 未刷机、未重启（重启由崩溃触发） | ✅ |
| 两个仓库未触碰 | ✅ |

**关于 PPS 充电器补采**：当前**不需要**——在崩溃原因查清并修复前，不应再次加载本探针；即使接 PPS 充电器，也无法绕过首次 `insmod` 后的崩溃。待修复后重测时，若仅连 PC USB 导致 `seen_cb/pdo/mon=0`，再按计划补采。

---

## 第 5 节：崩溃原因分析与下一步（**不建议原样重试**）

**已确认的代码缺陷（非本次崩溃直接证据，但必须修）**

- `oplus_cpa_protocol_get_power(x0, w1)` 的 **`x0` 是 `struct oplus_mms *`（topic），不是 `struct oplus_cpa *`**：反汇编 0x5b78c `bl oplus_mms_get_drvdata`，随后 `ldr w8,[x0,#0x32c]` 等。探针的 `cpa_pre` 把 `x0` 当作 `cpa` 直接读 `cpa+0x32c`，读到的其实是 `mms+0x32c`（`struct oplus_mms` 0x5a8 字节，读不越界，故不致命，但数据是错的）。

**崩溃候选（需崩溃栈才能定位）**

1. `take_snap()` 的 strategy 段：`chip+0x7f0 → puc_strategy → soc_curves[0].temp_curves[0]` 的 `rows` 指针若被误判为合法内核指针并解引用，可能缺页；
2. `mon_pre` 的 `chip = work - 0x190`（已由 BTF + 反汇编双证，但仍依赖偏移稳定）；
3. `kname_eq()`/`strategy` 段对 `client_strs`/`rows` 指针的间接读；
4. 构建期 `-fsanitize=array-bounds/local-bounds/undefined-trap-on-error` 若被触发会直接 `BUG()`。

**下一步建议（待你决定，未执行）**

- 优先取回崩溃 minidump（设备 `last_boot_reason` 指向 Minidump，但 `/data/*ramdump` 为空，需确认其存放分区/工具）；
- 若取不到：把探针拆成**最小版本**再逐项开（例如只保留 `oplus_pps_curr_vote_callback` 一个 kprobe、只读 `votable` 的 `num_votes/client_strs`，完全去掉 strategy/cpa/mon 读取），每轮只加一个读取面，逐步定位；
- 同时修复 `cpa_pre` 的 `mms` 误用（改为 kprobe 入口处取 `x0` 后不直接读，或换一个以 `cpa` 为 `x0` 的入口）。

**Phase 3-B 门禁**：本轮熔断停止，未进入 Phase 4，未编写任何写入版代码。
