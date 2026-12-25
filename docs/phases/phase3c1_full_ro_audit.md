# Phase 3-C-1 完整只读探针离线审计（puc_strategy 曲线 + 修正后 CPA 采样）

- 结论：**7 项硬门禁全部 PASS**。`poc_ro_full/pps55w_ro_full.ko` 已用 `<gki66-kernel-tree>` 重编，`this_module=0x600`、`init_module=0x188`、`cleanup_module=0x5b8`、kCFI `0x36b1c5a6`、`note.gnu.property=0x02000000`、`guard offset=1568`、未定义符号全在白名单内、`__versions` 9/9 非零且逐比特一致、源码 0 处目标写入。
- 模块共 **2 个 kprobe**：`oplus_pps_curr_vote_callback`（cb）与 `oplus_cpa_protocol_get_power`（cpa，可开关）；**未挂** `oplus_pps_monitor_work` / `oplus_pps_pdo_set`。
- 全程离线：未执行 `adb`、未碰手机、未改 `<kernel-tree>/...` 原目录、未改两个业务仓库、未安装任何包。

---

## 第 1 节：Step 0 — BTF 复核 `puc_strategy_data` / `puc_strategy_soc_curves`

`scripts/btf_dump.py puc_strategy_data puc_strategy_soc_curves puc_strategy_temp_curves` 输出：

```
struct puc_strategy_data (size=0x14 / 20 bytes)
  +0x000  target_vbus                            <base:518>
  +0x004  target_vbat                            <base:518>
  +0x008  target_ibus                            <base:518>
  +0x00c  <base_str:0>                           union <base_str:0>
  +0x010  target_time                            <base:518>

struct puc_strategy_soc_curves (size=0x60 / 96 bytes)
  +0x000  temp_curves                            struct puc_strategy_temp_curves[6]

struct puc_strategy_soc_curves (size=0x80 / 128 bytes)   ← UFCS 侧变体（本探针不用）
  +0x000  temp_curves                            struct puc_strategy_temp_curves[8]

struct puc_strategy_temp_curves (size=0x10 / 16 bytes)
  +0x000  <base_str:325>                         struct puc_strategy_data *
  +0x008  <base_str:49510>                       <base:13>
```

**核实结论**：每行 20 字节；`target_vbus=+0x00`、`target_vbat=+0x04`、`target_ibus=+0x08`；PPS 侧 `soc_curves` 每项 0x60（`temp_curves[6]`，步长 0x10，`rows` 指针 +0x00、`num` +0x08）——与源码读取偏移完全一致。

---

## 第 2 节：`pps55w_ro_full.c` 相对最小探针的增量

| 变更 | 说明 |
| --- | --- |
| `cb_pre` 返回值拆分 | `r_pps`（take_snap）与 `r_vot`（take_vot）分开；`r_pps<0` 时置 `fp_fail=1` 并只打印一次 `FP_FAIL`，不再被 `take_vot` 的返回值覆盖 |
| `read_puc`（bool，默认 1） | PPS 指纹通过后读 `p = rd64(chip+0x7f0)`；`kaddr_valid(p)` 后遍历 `soc_curves[0]` 的 6 个 `temp_curves`（步长 0x10），`rows=rd64(tc)`、`num=rd32(tc+8)`，仅当 `kaddr_valid(rows) && 1<=num<=64` 时读首行 `vbus/vbat/ibus` |
| `hook_cpa`（bool，默认 1） | 仅当为 1 时在 `init` 注册 `oplus_cpa_protocol_get_power`，独立 `cpa_reg` 标志在 `exit` 安全注销 |
| CPA 采样（RCA 修正） | `x0` 为 `struct oplus_mms *` → `cpa = rd64(mms+0x1e0)`；先 `kaddr_valid(mms)`→`kaddr_valid(cpa)`；指纹 `rd32(cpa+0x328)!=0` 且首项 `protocol∈[1..5]`、`power_mw∈[1..200]`；通过后读 `cpa+0x32c` 起最多 6 条 `{protocol, power_mw, max_power_mw}`，置 `cpa_valid=1` |
| `stat` 输出 | 精简紧凑：`pps/vot/cpa` 状态、`seen_cb/seen_cpa`、offsets、config、limits、high[6]、votable、`puc[0..5]`（`num:vbus/vbat/ibus`）、cpa 表项、`chip_lo12/cpa_lo12`；单次输出约 300–400 字节（< 2048） |

---

## 第 3 节：7 项离线硬门禁原始输出（`scripts/verify_full.py`）

```
== 7 项硬门禁 ==
1_this_module_0x600              PASS
2_init_module_0x188              PASS
3_cleanup_module_0x5b8           PASS
4_kcfi_0x36b1c5a6                PASS
5_note_property_0x02000000       PASS
6_guard_offset_1568              PASS
7a_undef_within_whitelist        PASS
7b_versions_nonzero_and_match    PASS
7c_source_zero_target_write      PASS
ALL_PASS: True
undef(8): __stack_chk_fail, _printk, alt_cb_patch_nops, memcpy, memset, param_ops_bool, register_kprobe, unregister_kprobe
versions(9): __stack_chk_fail=0xf0fdf6cb _printk=0x92997ed8 alt_cb_patch_nops=0xa65c6def memcpy=0x4829a47e
             memset=0xdcb764ad module_layout=0x4e276f37 param_ops_bool=0x327f4ed5 register_kprobe=0x0472cf3b
             unregister_kprobe=0xeb78b1ed
kcfi=0x36b1c5a6 guard=1568 note=['02000000']
src_audit: {'WRITE_ONCE': 0, 'copy_to_user': 0, 'probe_kernel_write': 0, 'target_ptr_assign': 0, 'target_field_assign': 0, 'memset': 1, 'memcpy': 1}
```

| 项目 | 结果 |
| --- | --- |
| 产物 | `poc_ro_full/pps55w_ro_full.ko`，**221,896 字节** |
| SHA-256 | `c69e34491add093b293aefb8e2d2a40e44722484eb155d8c4c6451e500293030` |
| vermagic | `6.6.118-4k SMP preempt mod_unload modversions aarch64` |
| `this_module` / 未定义符号 / `__versions` | 0x600 / 8 个（全在白名单）/ 9 条全非零且一致 |
| 模块内 kprobe 符号 | 仅 `oplus_pps_curr_vote_callback`、`oplus_cpa_protocol_get_power`（无 `oplus_pps_monitor_work`/`oplus_pps_pdo_set`/`puc_strategy` 字符串） |

---

## 第 4 节：0 写指令审计

| 检查项 | 命中 |
| --- | --- |
| `WRITE_ONCE` / `copy_to_user` / `probe_kernel_write` | 0 / 0 / 0 |
| 目标指针赋值 `*(...)=` | **0** |
| 目标字段赋值 `chip->x =` / `cpa->x =` / `votable->x =` / `mms->x =` | **0** |
| `memset(` / `memcpy(` | 1 / 1（均为本地栈 `struct ro_snap s`） |

**Phase 3-C-1 门禁**：7 项全绿，本轮到此停止；未插手机、未执行 `adb`；等你审查后放行，再上真机连 PPS 充电器一次性补采 Phase 4 基线。
