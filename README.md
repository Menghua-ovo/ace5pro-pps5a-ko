<div align="center">

<h1>Ace 5 Pro (PKR110) 5A PPS No-DTBO PoC</h1>

<p><b>English · <a href="README_CN.md">简体中文</a></b></p>

<p><b>Menghua-ovo · Reversible Kernel Write PoC for Stock 3A DTBO on OnePlus Ace 5 Pro (v0.4 · Research Archive / EOL)</b></p>

<p>Demonstrates unlocking 5A PPS charging on stock 3A DTBO without flashing, rebooting, or persistence via 2 kprobes and 25 controlled reversible writes. Preserved strictly as a research archive; no flashable ZIP provided.</p>

<p>
  <img src="https://img.shields.io/badge/Status-Research%20Archive%20(EOL)-6e7681?style=flat-square" alt="Research Archive" />
  <img src="https://img.shields.io/badge/Device-OnePlus%20Ace%205%20Pro-eb0028?style=flat-square&logo=oneplus&logoColor=white" alt="Device" />
  <img src="https://img.shields.io/badge/Kernel-GKI%206.6.118-FCC624?style=flat-square&logo=linux&logoColor=black" alt="GKI 6.6.118" />
  <a href="https://github.com/Menghua-ovo/ace5pro-pps5a-ko/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Menghua-ovo/ace5pro-pps5a-ko?style=flat-square&label=License&color=0969da" alt="License" /></a>
</p>

<p>
  <a href="https://github.com/Menghua-ovo/menghua-tempo"><img src="https://img.shields.io/badge/Daily%20Use-Menghua%20Tempo-0f9d8a?style=flat-square&logo=github&logoColor=white" alt="Menghua Tempo" /></a>
  <a href="https://qm.qq.com/q/8QIkbbEARG"><img src="https://img.shields.io/badge/Project%20MHT%20QQ%20Community-1139289736-12B7F5?style=flat-square&logo=qq&logoColor=white" alt="QQ Community: Project MHT (1139289736)" /></a>
</p>

<p>
  <a href="#what-this-is">Overview</a> ·
  <a href="#architecture-comparison">Comparison</a> ·
  <a href="#known-limitations">Limitations</a> ·
  <a href="#building">Build</a> ·
  <a href="#offline-verification-gate">Verification</a> ·
  <a href="#related-projects">Related Projects</a> ·
  <a href="https://github.com/Menghua-ovo/menghua-tempo">Go to Menghua Tempo</a>
</p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/wing-divider-dark.svg" />
    <img src="docs/images/wing-divider-light.svg" width="100%" alt="" />
  </picture>
</p>

</div>

> [!WARNING]
> **⚠️ Archived (End-of-Life · Research Record Only)**
>
> **For daily 55W PPS without modifying DTBO, use [`Menghua Tempo (Menghua-ovo/menghua-tempo)`](https://github.com/Menghua-ovo/menghua-tempo)** (built-in Hook G enabled by default). While this PoC independently proved reversible 5A PPS unlocking on stock 3A DTBO (**38.27 W** battery side, 25/25 writes cleanly restored), upstream `op13-cvchg v2.5.0+` introduced dynamic ARM64 instruction decoding + single-point OCP alignment (Hook G). To avoid dual-implementation fragmentation, **Menghua Tempo** adopts the unified upstream approach (**44.40 W / `ibat=5042 mA`** peak on PKR110, atomic restore to `4400 mA`, 0 FAILSAFE / 0 canary). This repo (`v0.4`, 2026-12-25) remains strictly as a research archive.

> [!CAUTION]
> **Coexistence Red Line: NEVER load this module alongside [`Menghua Tempo`](https://github.com/Menghua-ovo/menghua-tempo) (`cvchg.ko`) or upstream `op13-cvchg`!** Concurrent loading mutates shared vendor driver structures without a common lock, triggers `cvchg.ko`'s neighborhood canary via `LIM_IBAT_OPLUS (+0xe4)` writes, and corrupts saved originals on unload.

## What This Is

OnePlus Ace 5 Pro (`PKR110`, GKI `6.6.118`) ships with a 3A PPS DTBO (`MAX_VOTER=3000`). This **GPL-2.0 kernel module** uses **2 kprobes + 25 controlled reversible writes** to lift PPS current ceilings to 5A-DTBO parity in RAM without flashing, rebooting, or modifying DTBO—restoring 100% of values on `rmmod`.

## Architecture Comparison

| Dimension | This PoC (`v0.4` · Research Archive) | Menghua Tempo `Menghua-ovo/menghua-tempo` (Hook G) |
| :--- | :--- | :--- |
| **Offset Discovery** | Fixed struct offsets (pinned to `6.6.118`) | Dynamic ARM64 instruction decoding (zero hardcoded offsets) |
| **Write Surface** | 25 writes (votable / limits / puc / CPA) | Single-point cell OCP alignment (`pps_ibat_over_third` 4400→6400 mA) |
| **Integrity Guard** | Static pre-write fingerprint | Bounds check + live neighborhood canary (`canary=0`) |
| **PKR110 Stock 3A DTBO Peak** | **38.27 W** battery (`ibat=-4313 mA`) | **44.40 W** battery (`ibat=5042 mA`) |
| **Unload / Restore** | 25/25 restored, `MAX_VOTER=3000` | Atomic writeback to `4400 mA`, 0 FAILSAFE / 0 canary |
| **Recommendation** | Mechanism study only | **Recommended daily driver** |

## Known Limitations

1. **Hardcoded `6.6.118` offsets**: `chip = work - 0x190`, `chip+0xd0/+0x7f0`, and `mms+0x1e0/+0x328` are pinned to one firmware build and risk bad dereferences across OTA layout shifts.
2. **Lockless votable slot write**: Writing `votable+0x020+idx*0x18+4` bypasses `vote_lock` and races concurrent `vote()` calls.
3. **Broad 25-item write surface**: Touching `LIM_IBAT_OPLUS (+0xe4)` affects the official charger path and trips `cvchg.ko` canary guards.
4. **Module param semantics**: `dry_run` / `patch_cpa` / `patch_over_limits` are `0644` even though `g_pps_done` / `g_cpa_done` latch on first hit.

## Measured Results (Phase 4-B5, Stock 3A DTBO, 25% SOC, Screen Off 120s)

| Metric | Value |
| --- | --- |
| Adapter APDO | `pdo[4]` 5–11 V / 5 A, `pdo[5]` 5–20 V / 3.4 A |
| Peak `set_pps_config` request | **9740 mV / 5000 mA** |
| Peak negative `ibat now` | **−4313 mA** |
| Battery-side peak (2S) | **2 × 4.452 V × 4.298 A = 38.27 W** (~42 W adapter side) |
| Writes / Restores | **25 / 25**, `restored_fail=0`, `MAX_VOTER` restored to **3000** |
| Kernel errors | **0** (Oops/BUG/WARNING/CFI/kCFI/KASAN/avc) |
| Remaining ceiling | `LIMIT_FCL_VOTER = 4250 mA` (gauge FCL guard, shared by 3A/5A) |

## 25-Item Write Manifest (`src/pps55w_rw_poc.c`)

| # | Target | Allowlist Precondition | New Value |
| --- | --- | --- | --- |
| 1 | `MAX_VOTER`: `votable+0x020+idx*0x18+4` | `==3000`, `en==1` | 5000 |
| 1b | `config.curr_max_ma`: `chip+cfg_off+8` | `==3000` | 5000 |
| 2 | `limits+0x8c..0xa0` (high0..2 / low2..0, 6 items) | `∈[1000..5000]` | `[5000,4000,3000,4000,5000,5000]` |
| 2b | `limits+0x70` (`normal_current`) | `==3000` | 5000 |
| 3 | `puc` curve rows (11 rows) | `vbus==11000`, `vbat∈[3800..4495]`, `ibus==3000` | `si≤3→5000`, `si==4→4000`, `si==5` untouched |
| 4 | `limits+0xb4` (`over`) | `==3000` | 5000 (`patch_over_limits=1` only) |
| 4b | `limits+0xe0/0xe4` (`ibat_over`) | `==4400` | 6400 (`patch_over_limits=1` only) |
| 5 | CPA PPS slot `max_power_mw(+8)` / `max_power_dynamic(+0xc)` | `==33000` | 55000 (`patch_cpa=1` only) |

## Untouched Safety Red Lines

- `pps_full_normal_hw_vbat` (4540), `pps_full_warm_vbat` (4130), and all `full_*_vbat` cutoffs;
- Thermal zone temperature thresholds (`batt_high_temp0..2` / `batt_low_temp0..2`, incl. `limits+0x88`);
- `pps_timeout_oplus/third` (14888) and **`LIMIT_FCL_VOTER`** (4250 mA gauge FCL protection).

## Module Parameters (`0644`)

| Parameter | Default | Description |
| --- | --- | --- |
| `dry_run` | **1** | `1` = read-only dry run (`plan_writes` only, zero memory writes); `0` = perform controlled writes |
| `force_bad_fp` | 0 | `1` = simulate OTA drift (`cfg_off+4`), failing fingerprint check with `writes=0` |
| `patch_cpa` | 1 | Patch CPA PPS power 33000→55000 |
| `patch_over_limits` | 0 | Also patch `over_high_or_low` (3000→5000) and `ibat_over` (4400→6400) |

## Building

```bash
# Requires matching GKI 6.6 kernel tree with CONFIG_DEBUG_INFO_BTF_MODULES=y and LLVM=1
make -C src KDIR=/path/to/gki66-kernel-tree
```

External symbols must stay within the 11-symbol GKI 6.6 allowlist (`__stack_chk_fail`, `_printk`, `alt_cb_patch_nops`, `kstrtoint`, `memcpy`, `memset`, `module_layout`, `param_ops_bool`, `param_ops_int`, `register_kprobe`, `unregister_kprobe`).

## Offline Verification Gate

```bash
# Replace <data-dir> placeholders at top of scripts/verify_rw.py first
python3 scripts/verify_rw.py
```

Checks 7 invariants: `this_module=0x600`, `init_module=0x188`, `cleanup_module=0x5b8`, kCFI `0x36b1c5a6`, `.note.gnu.property=0x02000000`, `stack_canary=1568`, allowlisted undefined symbols + bit-exact `__versions`.

## Repository Layout

```
src/        Controlled reversible write PoC (pps55w_rw_poc.c + Makefile + host mock headers)
legacy/     Early read-only probes (poc_ro_min / poc_ro_full / poc_ro)
scripts/    Offline verification gate & trace analysis scripts
docs/       Final & phase reports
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
    <img src="docs/images/tempo-eco-badge-light.svg" height="28" alt="Menghua Tempo Ecosystem" />
  </picture>
</p>
</div>

## Related Projects

| Repository | Scope & Role | Notes / Coexistence |
| :--- | :--- | :--- |
| [**`menghua-tempo`**](https://github.com/Menghua-ovo/menghua-tempo) | **Primary Suite** · Menghua Tempo | All-in-one OPLUS/OnePlus charging & system tuning module (**tailored for Ace 5 Pro**); includes Hook G no-DTBO 55W PPS by default |
| [**`ace5pro-dtbo-tweaker`**](https://github.com/Menghua-ovo/ace5pro-dtbo-tweaker) | **Offline DTBO Tool** · Tempo DTBO (`PKR110` only) | Hardware-level DTBO unlocker (5A PPS, 7A UFCS, ≤144 Hz / 218 Hz OC, AVB-safe); **never relock BL** |
| [**`ace5pro-lz4kds-zram`**](https://github.com/Menghua-ovo/ace5pro-lz4kds-zram) | **Standalone ZRAM** · `v1.1.1` (`PKR110` only) | Pure-source GPL-2.0 `LZ4KDS + SDDC` KSU `preinit` module (ColorOS 15–17); mutually exclusive with Menghua Tempo built-in (`rc=7` auto-yield) |
| [**`ace5pro-pps5a-ko`**](https://github.com/Menghua-ovo/ace5pro-pps5a-ko) (this repo) | **Research Archive** (EOL · `v0.4`) | Early reversible 5A PPS PoC archive; **never load alongside `cvchg.ko`** |
| [`Ace5Pro-Touch-Module`](https://github.com/Menghua-ovo/Ace5Pro-Touch-Module) | **Archived** (EOL · `V1.1.1`) | Early standalone touch sampling rate module, merged into `menghua-tempo` |
| [`ace5pro-dtbo-charging-tweaker`](https://github.com/Menghua-ovo/ace5pro-dtbo-charging-tweaker) | **Archived** (EOL · `v1.0.0`) | Early charging-only DTBO tweaker, superseded by `ace5pro-dtbo-tweaker` |

## Scope, Credits & Disclaimer

- **Verified only on** stock OnePlus Ace 5 Pro (`PKR110`) GKI `6.6.118-android15-8-g9bc34d5b0c79-abogki537459655-4k`; other devices or OTA builds are unverified.
- **Credits**: Thanks to [`aapplle/op13-cvchg`](https://github.com/aapplle/op13-cvchg) and its author **枫落1911** for kernel implementation review and feedback.
- **Maintainer & Community**: GitHub [**@Menghua-ovo**](https://github.com/Menghua-ovo) / Coolapk [**@使一颗心免于哀伤_**](https://www.coolapk.com/u/2890594) · QQ Group [**Project MHT · Menghua Modding Community**](https://qm.qq.com/q/8QIkbbEARG) (`1139289736`, multi-project open-source & Android modding group).
- **Disclaimer**: Strictly for personal research and study; unaffiliated with OnePlus/OPPO; contains zero proprietary binaries or raw DTBO images; provided **"AS-IS"** under **GPL-2.0** (see [LICENSE](LICENSE)).
