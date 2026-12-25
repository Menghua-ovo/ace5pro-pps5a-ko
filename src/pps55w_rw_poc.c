// SPDX-License-Identifier: GPL-2.0
/*
 * pps55w_rw_poc.c — 一加 Ace 5 Pro（PKR110）55W PPS 免改 DTBO 预研
 * Phase 4-A：受控、可逆、默认只读（dry_run=1）的写入 PoC。
 *
 * 安全设计：
 *   - dry_run 默认 1：仅统计"拟修改条目数 plan_writes"，绝不执行任何 WRITE_ONCE；
 *   - 只有显式 insmod ... dry_run=0 才执行受控写入；
 *   - 所有写入经 patch_u32()：白名单由调用方保证 + 备份 g_bak[256] + 回读校验；
 *   - 任何单步失败立即 rollback_all()（逆序还原）并置 aborted=1；
 *   - module_exit 先注销 kprobe，再 rollback_all() 100% 还原并打印 restored_ok/fail；
 *   - 永不触碰 vbat 截止电压、温区温度门限、timeout、batt_low_temp0 (+0x88)。
 *
 * 符号预算：GKI 6.6 11 符号白名单（与 cvchg.c 同集合），不引入 mutex/kmalloc/workqueue/
 * kallsyms_lookup_name/strncmp；最多 2 个 kprobe（mon + cpa，均带独立 reg 标志）。
 * Phase 4-B3 修正：PPS 触发点由 oplus_pps_curr_vote_callback 改为 oplus_pps_monitor_work
 * （vote() 仅在结果变化时回调，25% 电量三票恒为 3000 导致 0 命中），chip = x0 - 0x190。
 */
#include <linux/atomic.h>
#include <linux/errno.h>
#include <linux/irqflags.h>
#include <linux/kernel.h>
#include <linux/kprobes.h>
#include <linux/module.h>
#include <linux/moduleparam.h>
#include <linux/string.h>
#include <linux/types.h>

/* ---------------------------------------------------------------- 常量 */

#define CHIP_ANCHOR_LO		0x000U
#define CHIP_ANCHOR_HI		0x200U
#define CHIP_CFG_LO		0x800U
#define CHIP_CFG_HI		0x980U
#define CHIP_SIZE		0xcb0U
#define CFG_TO_LIMITS		0xb0U
#define CHIP_STRATEGY_OFF	0x7f0U
#define CHIP_PPS_CURR_VOT_OFF	0xd0U	/* BTF: struct oplus_pps.pps_curr_votable */
#define CHIP_CFG_EXPECT		0x888	/* BTF: struct oplus_pps.config 偏移指纹 */

#define LIM_NORMAL_CUR		0x70U
#define LIM_HIGH_CUR0		0x8cU	/* 修正：high_current0..2 (0x8c/0x90/0x94) + low_current2..0 (0x98/0x9c/0xa0) */
#define LIM_OVER_CUR		0xb4U
#define LIM_TEMP_NUM		0x4cU
#define LIM_HW_VBAT		0xc4U
#define LIM_WARM_VBAT		0xc8U
#define LIM_TMO_OPLUS		0xdcU
#define LIM_IBAT_THIRD		0xe0U
#define LIM_IBAT_OPLUS		0xe4U

#define VOT_NUM			0x320U
#define VOT_VOTES		0x020U
#define VOT_STRIDE		0x18U
#define VOT_CLIENT_STRS		0x380U
#define VOT_EFF			0x32cU
#define VOT_FORCE_ACTIVE	0x4a8U
#define VOT_MAX_CLIENTS		32

#define PUC_SOC_CURVES		0x010U
#define PUC_SOC_STRIDE		0x60U
#define PUC_TEMP_STRIDE		0x10U
#define PUC_TEMP_NUM		6
#define PUC_ROW_SIZE		20U

#define MMS_DRV_DATA		0x1e0U
#define CPA_SUPPORTED		0x328U
#define CPA_PRIO_TABLE		0x32cU
#define CPA_PRIO_STRIDE		0x10U
#define CPA_MAX_ENTRIES		6

#define KERN_VA_MIN		0xffff000000000000ULL
#define BAK_MAX			256

/* ---------------------------------------------------------------- 参数 */

static bool dry_run = 1;	/* 1 = 只统计不写（默认）；0 = 执行受控写入 */
module_param(dry_run, bool, 0644);
MODULE_PARM_DESC(dry_run, "1 = read-only planning (default); 0 = apply controlled writes");

static bool force_bad_fp;	/* 1 = 模拟 OTA 漂移，指纹失败，断言 writes==0 */
module_param(force_bad_fp, bool, 0644);
MODULE_PARM_DESC(force_bad_fp, "1 = simulate OTA drift (cfg_off +4); writes must stay 0");

static bool patch_cpa = 1;	/* 1 = 同步修补 CPA PPS 功率 33000->55000 */
module_param(patch_cpa, bool, 0644);
MODULE_PARM_DESC(patch_cpa, "1 = patch CPA PPS power 33000 -> 55000 mW");

static bool patch_over_limits;	/* 0 = 不碰 over/ibat 门限；1 = 白名单 3000->5000 / 4400->6400 */
module_param(patch_over_limits, bool, 0644);
MODULE_PARM_DESC(patch_over_limits, "1 = also raise over_high_or_low 3000->5000 and ibat_over 4400->6400");

/* ---------------------------------------------------------------- 计数 */

static atomic_t g_seen_cb = ATOMIC_INIT(0);
static atomic_t g_seen_cpa = ATOMIC_INIT(0);

/* ---------------------------------------------------------------- 工具 */

static int int_str(char *buf, int v)
{
	char rev[12];
	unsigned int u;
	int n = 0, r = 0, i;

	if (v < 0) {
		buf[n++] = '-';
		u = 0U - (unsigned int)v;
	} else {
		u = (unsigned int)v;
	}
	if (u == 0U) {
		buf[n++] = '0';
		return n;
	}
	while (u > 0U && r < (int)sizeof(rev)) {
		rev[r++] = (char)('0' + (u % 10U));
		u /= 10U;
	}
	for (i = r - 1; i >= 0; i--)
		buf[n++] = rev[i];
	return n;
}

static inline int kptr_valid(u64 p)
{
	if (p < KERN_VA_MIN)
		return 0;
	if (p >= (u64)-4096LL)
		return 0;
	return 1;
}

static inline int kaddr_valid(u64 p)
{
	return kptr_valid(p) && !(p & 7ULL);
}

static inline u32 rd32(u64 a)
{
	return READ_ONCE(*(volatile u32 *)a);
}

static inline u64 rd64(u64 a)
{
	return READ_ONCE(*(volatile u64 *)a);
}

static int kname_eq(u64 kptr, const char *lit, int max)
{
	int i;

	if (!kptr_valid(kptr))
		return 0;
	for (i = 0; i < max; i++) {
		char c = (char)READ_ONCE(*(volatile char *)(kptr + (u64)i));

		if (c != lit[i])
			return 0;
		if (c == '\0')
			return 1;
	}
	return 0;
}

/* ---------------------------------------------------------------- 自旋锁 */

static atomic_t g_lock = ATOMIC_INIT(0);

static int snap_lock(unsigned long *flags)
{
	local_irq_save(*flags);
	if (atomic_cmpxchg_acquire(&g_lock, 0, 1) != 0) {
		local_irq_restore(*flags);
		return 0;
	}
	return 1;
}

static void snap_unlock(unsigned long flags)
{
	atomic_set_release(&g_lock, 0);
	local_irq_restore(flags);
}

/* ---------------------------------------------------------------- 备份表 */

struct bak_entry {
	u64 addr;
	u32 old;
	u32 expect;
	u8 valid;
};

static struct bak_entry g_bak[BAK_MAX];
static int g_bak_n;
static int g_plan_writes, g_writes;
static int g_aborted;
static int g_restored_ok, g_restored_fail;

/* 逆序还原全部已改项；只读回读校验。任何上下文可调用（不睡眠）。 */
static void rollback_all(void)
{
	int i;

	g_restored_ok = 0;
	g_restored_fail = 0;
	for (i = g_bak_n - 1; i >= 0; i--) {
		if (!g_bak[i].valid)
			continue;
		WRITE_ONCE(*(volatile u32 *)g_bak[i].addr, g_bak[i].old);
		smp_wmb();
		if (rd32(g_bak[i].addr) == g_bak[i].old)
			g_restored_ok++;
		else
			g_restored_fail++;
		g_bak[i].valid = 0;
	}
	g_bak_n = 0;
}

/*
 * 唯一的目标写入入口（另一处 WRITE_ONCE 在 rollback_all 的还原路径）。
 * 返回 0 = 成功/跳过/计划；<0 = 失败（调用方须 rollback_all + aborted=1）。
 */
static int patch_u32(u64 addr, u32 new_val)
{
	u32 cur;
	int i;

	if (!kptr_valid(addr) || (addr & 3ULL))
		return -EINVAL;
	cur = rd32(addr);
	if (cur == new_val)
		return 0;	/* 幂等：已是目标值 */
	if (dry_run) {
		g_plan_writes++;
		return 0;	/* 默认只读：绝不写 */
	}
	if (g_bak_n >= BAK_MAX)
		return -ENOSPC;
	for (i = 0; i < g_bak_n; i++) {
		if (g_bak[i].addr == addr)
			return 0;	/* 同一地址只备份一次，防覆盖原值 */
	}
	g_bak[g_bak_n].addr = addr;
	g_bak[g_bak_n].old = cur;
	g_bak[g_bak_n].expect = new_val;
	g_bak[g_bak_n].valid = 1;
	g_bak_n++;
	WRITE_ONCE(*(volatile u32 *)addr, new_val);
	smp_wmb();
	g_writes++;
	if (rd32(addr) != new_val)
		return -EIO;
	return 0;
}

/* ---------------------------------------------------------------- 快照 */

struct puc_slot {
	int num, vbus, vbat, ibus;
};

struct ro_snap {
	int pps_valid, vot_valid, cpa_valid;
	int fp_ok, fp_fail, fp_bits;
	int votable_off, cfg_off, limits_off;
	int nvotes, max_idx, max_en, max_val, eff, force_active;
	int cfg_vbus, cfg_cur, cfg_p75, cfg_p85;
	int lim_temp_num, lim_normal, lim_over, lim_hw_vbat, lim_warm_vbat;
	int lim_tmo, lim_ibat_third, lim_ibat_oplus;
	int high[6];
	int puc_ok, puc_n;
	struct puc_slot puc[PUC_TEMP_NUM];
	int cpa_ok, cpa_n;
	int cpa_proto[CPA_MAX_ENTRIES], cpa_pow[CPA_MAX_ENTRIES];
	int cpa_maxpow[CPA_MAX_ENTRIES], cpa_dynpow[CPA_MAX_ENTRIES];
};

static struct ro_snap g_snap;
static u64 g_chip;
static u64 g_cpa;

/* puc 统计 */
static int g_puc_rows;		/* 扫描行数 */
static int g_puc_hit;		/* 满足条件（拟改）行数 */
static int g_soc_sample[6][3];	/* 每 SOC 段 temp_curves[0] 首行 vbus/vbat/ibus */
static int g_soc_ok[6];

static int take_snap(u64 chip, u64 votable)
{
	int i, hits = 0, cfg = -1, lim, vot_off = -1;
	u32 v;
	u64 p;

	if (!kaddr_valid(chip))
		return 0;

	if (kptr_valid(votable)) {
		for (i = (int)CHIP_ANCHOR_LO; i < (int)CHIP_ANCHOR_HI; i += 8) {
			if (rd64(chip + (u64)i) == votable) {
				vot_off = i;
				break;
			}
		}
		if (vot_off < 0)
			return -1;
	}

	for (i = (int)CHIP_CFG_LO; i < (int)CHIP_CFG_HI; i += 4) {
		if (rd32(chip + (u64)i) == 11000U) {
			v = rd32(chip + (u64)i + 8U);
			if (v == 3000U || v == 5000U) {
				cfg = i;
				break;
			}
		}
	}
	if (cfg < 0)
		return -1;

	if (force_bad_fp)
		cfg += 4;
	if (rd32(chip + (u64)cfg) != 11000U)
		return -1;
	v = rd32(chip + (u64)cfg + 8U);
	if (v != 3000U && v != 5000U)
		return -1;

	lim = cfg + (int)CFG_TO_LIMITS;
	if (lim + 0xe8 > (int)CHIP_SIZE)
		return -1;

	v = rd32(chip + (u64)lim + LIM_TEMP_NUM);
	if (v < 5U || v > 8U)
		return -1;

	v = rd32(chip + (u64)lim + LIM_NORMAL_CUR);
	if (v == 3000U || v == 5000U)
		hits++;
	v = rd32(chip + (u64)lim + LIM_OVER_CUR);
	if (v == 3000U || v == 4400U || v == 5000U)
		hits++;
	v = rd32(chip + (u64)lim + LIM_HW_VBAT);
	if (v >= 4500U && v <= 4560U)
		hits++;
	v = rd32(chip + (u64)lim + LIM_WARM_VBAT);
	if (v >= 4100U && v <= 4150U)
		hits++;
	v = rd32(chip + (u64)lim + LIM_TMO_OPLUS);
	if (v >= 14000U && v <= 16000U)
		hits++;
	v = rd32(chip + (u64)lim + LIM_IBAT_OPLUS);
	if (v == 4400U || v == 6400U)
		hits++;
	for (i = 0; i < 6; i++) {
		v = rd32(chip + (u64)lim + LIM_HIGH_CUR0 + (u64)(4 * i));
		if (v >= 1000U && v <= 6000U)
			hits++;
	}
	g_snap.fp_bits = hits;
	if (hits < 4)
		return -1;

	if (vot_off >= 0)
		g_snap.votable_off = vot_off;
	g_snap.cfg_off = cfg;
	g_snap.limits_off = lim;
	g_snap.cfg_vbus = (int)rd32(chip + (u64)cfg);
	g_snap.cfg_cur = (int)rd32(chip + (u64)cfg + 8U);
	g_snap.cfg_p75 = (int)rd32(chip + (u64)cfg + 0x18U);
	g_snap.cfg_p85 = (int)rd32(chip + (u64)cfg + 0x1cU);
	g_snap.lim_temp_num = (int)rd32(chip + (u64)lim + LIM_TEMP_NUM);
	g_snap.lim_normal = (int)rd32(chip + (u64)lim + LIM_NORMAL_CUR);
	g_snap.lim_over = (int)rd32(chip + (u64)lim + LIM_OVER_CUR);
	g_snap.lim_hw_vbat = (int)rd32(chip + (u64)lim + LIM_HW_VBAT);
	g_snap.lim_warm_vbat = (int)rd32(chip + (u64)lim + LIM_WARM_VBAT);
	g_snap.lim_tmo = (int)rd32(chip + (u64)lim + LIM_TMO_OPLUS);
	g_snap.lim_ibat_third = (int)rd32(chip + (u64)lim + LIM_IBAT_THIRD);
	g_snap.lim_ibat_oplus = (int)rd32(chip + (u64)lim + LIM_IBAT_OPLUS);
	for (i = 0; i < 6; i++)
		g_snap.high[i] = (int)rd32(chip + (u64)lim + LIM_HIGH_CUR0 + (u64)(4 * i));

	/* puc 采样（只读） */
	p = rd64(chip + CHIP_STRATEGY_OFF);
	if (kaddr_valid(p)) {
		int si, ti;

		g_snap.puc_ok = 1;
		for (si = 0; si < 6; si++) {
			for (ti = 0; ti < PUC_TEMP_NUM; ti++) {
				u64 tc = p + PUC_SOC_CURVES + (u64)(PUC_SOC_STRIDE * si) +
					 (u64)(PUC_TEMP_STRIDE * ti);
				u64 rows = rd64(tc);
				u32 num = rd32(tc + 8U);

				if (!kaddr_valid(rows) || num < 1U || num > 64U)
					continue;
				{
					u32 vbus = rd32(rows);
					u32 vbat = rd32(rows + 4U);
					u32 ibus = rd32(rows + 8U);

					/* 取该 SOC 段所有合法槽位中首行 ibus 最大（vbus==11000）者 */
					if (vbus == 11000U &&
					    (!g_soc_ok[si] || (int)ibus > g_soc_sample[si][2])) {
						g_soc_ok[si] = 1;
						g_soc_sample[si][0] = (int)vbus;
						g_soc_sample[si][1] = (int)vbat;
						g_soc_sample[si][2] = (int)ibus;
					}
				}
				if (si == 0) {
					g_snap.puc[ti].num = (int)num;
					g_snap.puc[ti].vbus = (int)rd32(rows);
					g_snap.puc[ti].vbat = (int)rd32(rows + 4U);
					g_snap.puc[ti].ibus = (int)rd32(rows + 8U);
					if (ti + 1 > g_snap.puc_n)
						g_snap.puc_n = ti + 1;
				}
			}
		}
	}

	g_chip = chip;
	g_snap.fp_ok = 1;
	g_snap.pps_valid = 1;
	return 1;
}

static int take_vot(u64 votable)
{
	int i, n;

	if (!kaddr_valid(votable))
		return 0;
	n = (int)rd32(votable + VOT_NUM);
	if (n < 1 || n > VOT_MAX_CLIENTS)
		n = 0;
	g_snap.nvotes = n;
	for (i = 0; i < n; i++) {
		u64 p = rd64(votable + VOT_CLIENT_STRS + (u64)(8 * i));

		if (kname_eq(p, "MAX_VOTER", 10)) {
			u64 b = votable + VOT_VOTES + (u64)(VOT_STRIDE * i);

			g_snap.max_idx = i;
			g_snap.max_en = (int)(rd32(b) & 0xffU);
			g_snap.max_val = (int)rd32(b + 4U);
			break;
		}
	}
	g_snap.eff = (int)rd32(votable + VOT_EFF);
	g_snap.force_active = (int)(rd32(votable + VOT_FORCE_ACTIVE) & 0xffU);
	g_snap.vot_valid = 1;
	return 1;
}

/* ---------------------------------------------------------------- 修补 */

static int patch_pps(u64 chip, u64 votable);

static int patch_pps(u64 chip, u64 votable)
{
	static const u32 tgt[6] = { 5000U, 4000U, 3000U, 4000U, 5000U, 5000U };
	int i, si, ti, r, ret, is_3a;
	u64 p, rows;
	u32 num, cur;

	if (force_bad_fp || g_aborted)
		return 0;
	is_3a = (g_snap.cfg_cur == 3000 || g_snap.max_val == 3000);

	/* 项 1：MAX_VOTER（votable+0x020+idx*0x18+4），仅 3000 -> 5000 */
	if (g_snap.max_idx >= 0 && g_snap.max_idx < VOT_MAX_CLIENTS && g_snap.max_en == 1) {
		u64 a = votable + VOT_VOTES + (u64)(VOT_STRIDE * g_snap.max_idx) + 4U;

		if (rd32(a) == 3000U) {
			ret = patch_u32(a, 5000U);
			if (ret)
				return ret;
		}
	}
	/* 项 1b：config.curr_max_ma 仅 3000 -> 5000 */
	if (g_snap.cfg_cur == 3000) {
		ret = patch_u32(chip + (u64)g_snap.cfg_off + 8U, 5000U);
		if (ret)
			return ret;
	}
	/* 仅在 3A 基线时抬升 limits 与 puc；5A DTBO 上纯幂等（plan_writes=0） */
	if (!is_3a)
		return 0;
	/* 项 2：high_current0..2 + low_current2..0（limits+0x8c..0xa0），只升不降 */
	for (i = 0; i < 6; i++) {
		u64 a = chip + (u64)g_snap.limits_off + LIM_HIGH_CUR0 + (u64)(4 * i);

		cur = rd32(a);
		if (cur < 1000U || cur > 5000U)
			continue;
		if (cur < tgt[i]) {
			ret = patch_u32(a, tgt[i]);
			if (ret)
				return ret;
		}
	}
	/* 项 2b：pps_strategy_normal_current（limits+0x70）默认 3A 必改：仅 3000 -> 5000 */
	{
		u64 a = chip + (u64)g_snap.limits_off + LIM_NORMAL_CUR;

		if (rd32(a) == 3000U) {
			ret = patch_u32(a, 5000U);
			if (ret)
				return ret;
		}
	}
	/* 项 3：puc 6x6 曲线堆数组（仅 PPS 行 3000 -> 分段上限） */
	p = rd64(chip + CHIP_STRATEGY_OFF);
	if (kaddr_valid(p)) {
		for (si = 0; si < 6; si++) {
			u32 seg = 0;

			if (si <= 3)
				seg = 5000U;
			else if (si == 4)
				seg = 4000U;
			else
				seg = 0U;	/* si==5 保持原值 */
			for (ti = 0; ti < PUC_TEMP_NUM; ti++) {
				u64 tc = p + PUC_SOC_CURVES + (u64)(PUC_SOC_STRIDE * si) +
					 (u64)(PUC_TEMP_STRIDE * ti);

				rows = rd64(tc);
				num = rd32(tc + 8U);
				if (!kaddr_valid(rows) || num < 1U || num > 64U)
					continue;
				for (r = 0; r < (int)num; r++) {
					u64 row = rows + (u64)(PUC_ROW_SIZE * r);
					u32 vbus = rd32(row);
					u32 vbat = rd32(row + 4U);
					u32 ibus = rd32(row + 8U);

					g_puc_rows++;
					if (seg > 3000U && vbus == 11000U &&
					    vbat >= 3800U && vbat <= 4495U &&
					    ibus == 3000U) {
						g_puc_hit++;
						ret = patch_u32(row + 8U, seg);
						if (ret)
							return ret;
					}
				}
			}
		}
	}
	/* 项 4：可选 over/ibat 门限 */
	if (patch_over_limits) {
		u64 a;

		a = chip + (u64)g_snap.limits_off + LIM_OVER_CUR;
		if (rd32(a) == 3000U) {
			ret = patch_u32(a, 5000U);
			if (ret)
				return ret;
		}
		a = chip + (u64)g_snap.limits_off + LIM_IBAT_THIRD;
		if (rd32(a) == 4400U) {
			ret = patch_u32(a, 6400U);
			if (ret)
				return ret;
		}
		a = chip + (u64)g_snap.limits_off + LIM_IBAT_OPLUS;
		if (rd32(a) == 4400U) {
			ret = patch_u32(a, 6400U);
			if (ret)
				return ret;
		}
	}
	return 0;
}

static int patch_cpa_power(void)
{
	int i, ret;

	if (force_bad_fp || g_aborted || g_snap.fp_fail)
		return 0;
	if (!patch_cpa || !g_snap.cpa_valid)
		return 0;
	for (i = 0; i < g_snap.cpa_n && i < CPA_MAX_ENTRIES; i++) {
		u64 e;

		if (g_snap.cpa_proto[i] != 2)	/* 仅 PPS */
			continue;
		e = g_cpa + CPA_PRIO_TABLE + (u64)(CPA_PRIO_STRIDE * i);
		if (rd32(e + 8U) == 33000U) {
			ret = patch_u32(e + 8U, 55000U);
			if (ret)
				return ret;
		}
		if (rd32(e + 0xcU) == 33000U) {
			ret = patch_u32(e + 0xcU, 55000U);
			if (ret)
				return ret;
		}
		if (rd32(e + 4U) == 33000U) {	/* power_mw 为 0 时绝不硬改 */
			ret = patch_u32(e + 4U, 55000U);
			if (ret)
				return ret;
		}
	}
	return 0;
}

/* ---------------------------------------------------------------- kprobe */

static int g_pps_done, g_cpa_done;

/*
 * 单一指针校验（不做盲扫）：v 必须是合法指针、num_votes∈[1..32]，
 * 且 client_strs 同时含 "MAX_VOTER" 与 "STEP_VOTER"。通过返回 1。
 */
static int verify_pps_curr_votable(u64 v)
{
	int n, j, has_max = 0, has_step = 0;

	if (!kaddr_valid(v))
		return 0;
	n = (int)rd32(v + VOT_NUM);
	if (n < 1 || n > VOT_MAX_CLIENTS)
		return 0;
	for (j = 0; j < n; j++) {
		u64 p = rd64(v + VOT_CLIENT_STRS + (u64)(8 * j));

		if (kname_eq(p, "MAX_VOTER", 10))
			has_max = 1;
		else if (kname_eq(p, "STEP_VOTER", 11))
			has_step = 1;
	}
	return (has_max && has_step) ? 1 : 0;
}

/*
 * oplus_pps_monitor_work(x0 = &chip->monitor_work)；monitor_work 位于 chip+0x190
 * （probe 在 chip+0x1a8 写 work.func，handler 序言 sub x20, x0, #0x190 双证）。
 * 顺序：先 PPS 强指纹（take_snap，不解引用任何 chip 外指针）→ 再按 cfg_off==0x888
 * 精确指纹直读单一槽位 chip+0xd0 → 再双票名校验 → 才 take_vot/patch。
 */
static int mon_pre(struct kprobe *kp, struct pt_regs *regs)
{
	u64 work = (u64)regs->regs[0];
	u64 chip, votable = 0;
	unsigned long flags;
	int r_pps = 0, r_vot = 0, ret = 0;

	(void)kp;
	atomic_inc(&g_seen_cb);
	if (g_pps_done || g_snap.fp_fail)
		return 0;	/* 已完成或已判失败：零锁开销直接返回 */
	if (work <= KERN_VA_MIN + 0x190ULL || !kaddr_valid(work))
		return 0;
	chip = work - 0x190ULL;
	if (!kaddr_valid(chip))
		return 0;
	if (!snap_lock(&flags))
		return 0;
	if (force_bad_fp) {
		g_snap.fp_fail = 1;
		snap_unlock(flags);
		pr_warn("pps55w_rw: FP_FAIL (force_bad_fp)\n");
		return 0;
	}
	/* 第 1 步：PPS 强指纹（不传 votable，不做任何指针解引用锚点） */
	if (!g_snap.pps_valid) {
		r_pps = take_snap(chip, 0);
		if (r_pps <= 0) {
			g_snap.fp_fail = 1;
			snap_unlock(flags);
			pr_warn("pps55w_rw: FP_FAIL\n");
			return 0;
		}
	}
	/* 第 2 步：仅当 cfg_off 精确 == 0x888 时直读单一槽位 chip+0xd0 并双票名校验 */
	if (g_snap.cfg_off == CHIP_CFG_EXPECT && !g_snap.vot_valid) {
		votable = rd64(chip + CHIP_PPS_CURR_VOT_OFF);
		if (verify_pps_curr_votable(votable)) {
			g_snap.votable_off = (int)CHIP_PPS_CURR_VOT_OFF;
			r_vot = take_vot(votable);
			if (r_vot > 0)
				g_snap.vot_valid = 1;
		} else {
			g_snap.fp_fail = 1;
		}
	}
	/* 第 3 步：快照齐全才执行受控修补 */
	if (!g_pps_done && g_snap.pps_valid && g_snap.vot_valid) {
		g_pps_done = 1;
		ret = patch_pps(chip, votable);
		if (ret) {
			g_aborted = 1;
			rollback_all();
		}
	}
	snap_unlock(flags);
	if (r_pps > 0)
		pr_info("pps55w_rw: pps snapshot taken\n");
	if (r_vot > 0)
		pr_info("pps55w_rw: vot snapshot taken\n");
	if (ret)
		pr_warn("pps55w_rw: patch error %d, rolled back\n", ret);
	return 0;
}

static int cpa_pre(struct kprobe *kp, struct pt_regs *regs)
{
	u64 mms = (u64)regs->regs[0];
	u64 cpa;
	unsigned long flags;
	int i, n = 0, ret = 0;

	(void)kp;
	atomic_inc(&g_seen_cpa);
	if (!kaddr_valid(mms))
		return 0;
	cpa = rd64(mms + MMS_DRV_DATA);
	if (!kaddr_valid(cpa))
		return 0;
	if (!snap_lock(&flags))
		return 0;
	if (!g_snap.cpa_valid) {
		u32 sup = rd32(cpa + CPA_SUPPORTED);
		u64 e = cpa + CPA_PRIO_TABLE;

		if (sup != 0U) {
			for (i = 0; i < CPA_MAX_ENTRIES; i++) {
				u64 ee = e + (u64)(CPA_PRIO_STRIDE * i);
				u32 proto = rd32(ee);
				u32 maxpow = rd32(ee + 8U);

				if (proto < 1U || proto > 5U)
					break;
				if (((sup >> proto) & 1U) == 0U)
					break;
				if (maxpow < 1000U || maxpow > 200000U)
					break;
				g_snap.cpa_proto[i] = (int)proto;
				g_snap.cpa_pow[i] = (int)rd32(ee + 4U);
				g_snap.cpa_maxpow[i] = (int)maxpow;
				g_snap.cpa_dynpow[i] = (int)rd32(ee + 0xcU);
				n = i + 1;
			}
		}
		if (n > 0) {
			g_cpa = cpa;
			g_snap.cpa_ok = 1;
			g_snap.cpa_n = n;
			g_snap.cpa_valid = 1;
		}
	}
	if (!g_cpa_done && g_snap.cpa_valid) {
		g_cpa_done = 1;
		ret = patch_cpa_power();
		if (ret) {
			g_aborted = 1;
			rollback_all();
		}
	}
	snap_unlock(flags);
	if (ret)
		pr_warn("pps55w_rw: cpa patch error %d, rolled back\n", ret);
	return 0;
}

static struct kprobe mon_kp = {
	.symbol_name = "oplus_pps_monitor_work",
	.pre_handler = mon_pre,
};
static struct kprobe cpa_kp = {
	.symbol_name = "oplus_cpa_protocol_get_power",
	.pre_handler = cpa_pre,
};

/* ---------------------------------------------------------------- stat */

static int stat_get(char *buf, const struct kernel_param *kp)
{
	struct ro_snap s;
	unsigned long flags;
	int n = 0, i;

	(void)kp;
	memset(&s, 0, sizeof(s));
	if (snap_lock(&flags)) {
		memcpy(&s, &g_snap, sizeof(s));
		snap_unlock(flags);
	}

	n += int_str(buf + n, dry_run ? 1 : 0); buf[n++] = ' ';
	n += int_str(buf + n, force_bad_fp ? 1 : 0); buf[n++] = ' ';
	n += int_str(buf + n, patch_cpa ? 1 : 0); buf[n++] = ' ';
	n += int_str(buf + n, patch_over_limits ? 1 : 0); buf[n++] = ' ';
	n += int_str(buf + n, g_aborted); buf[n++] = ' ';
	n += int_str(buf + n, g_plan_writes); buf[n++] = ' ';
	n += int_str(buf + n, g_writes); buf[n++] = ' ';
	n += int_str(buf + n, g_bak_n); buf[n++] = '\n';

	n += int_str(buf + n, s.pps_valid); buf[n++] = ' ';
	n += int_str(buf + n, s.vot_valid); buf[n++] = ' ';
	n += int_str(buf + n, s.cpa_valid); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_ok); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_fail); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_bits); buf[n++] = '\n';
	n += int_str(buf + n, atomic_read(&g_seen_cb)); buf[n++] = ' ';
	n += int_str(buf + n, atomic_read(&g_seen_cpa)); buf[n++] = '\n';
	n += int_str(buf + n, s.votable_off); buf[n++] = ' ';
	n += int_str(buf + n, s.cfg_off); buf[n++] = ' ';
	n += int_str(buf + n, s.limits_off); buf[n++] = '\n';
	n += int_str(buf + n, s.cfg_vbus); buf[n++] = ' ';
	n += int_str(buf + n, s.cfg_cur); buf[n++] = ' ';
	n += int_str(buf + n, s.cfg_p75); buf[n++] = ' ';
	n += int_str(buf + n, s.cfg_p85); buf[n++] = '\n';
	n += int_str(buf + n, s.lim_temp_num); buf[n++] = ' ';
	n += int_str(buf + n, s.lim_normal); buf[n++] = ' ';
	n += int_str(buf + n, s.lim_over); buf[n++] = ' ';
	n += int_str(buf + n, s.lim_hw_vbat); buf[n++] = ' ';
	n += int_str(buf + n, s.lim_warm_vbat); buf[n++] = ' ';
	n += int_str(buf + n, s.lim_tmo); buf[n++] = ' ';
	n += int_str(buf + n, s.lim_ibat_third); buf[n++] = ' ';
	n += int_str(buf + n, s.lim_ibat_oplus); buf[n++] = '\n';
	for (i = 0; i < 6; i++) {
		n += int_str(buf + n, s.high[i]);
		buf[n++] = (i == 5) ? '\n' : ' ';
	}
	n += int_str(buf + n, s.nvotes); buf[n++] = ' ';
	n += int_str(buf + n, s.max_idx); buf[n++] = ' ';
	n += int_str(buf + n, s.max_en); buf[n++] = ' ';
	n += int_str(buf + n, s.max_val); buf[n++] = ' ';
	n += int_str(buf + n, s.eff); buf[n++] = ' ';
	n += int_str(buf + n, s.force_active); buf[n++] = '\n';

	n += int_str(buf + n, s.puc_ok); buf[n++] = ' ';
	n += int_str(buf + n, s.puc_n); buf[n++] = ' ';
	n += int_str(buf + n, g_puc_rows); buf[n++] = ' ';
	n += int_str(buf + n, g_puc_hit); buf[n++] = '\n';
	for (i = 0; i < 6; i++) {
		n += int_str(buf + n, g_soc_ok[i] ? 1 : 0); buf[n++] = ':';
		n += int_str(buf + n, g_soc_sample[i][0]); buf[n++] = '/';
		n += int_str(buf + n, g_soc_sample[i][1]); buf[n++] = '/';
		n += int_str(buf + n, g_soc_sample[i][2]);
		buf[n++] = (i == 5) ? '\n' : ' ';
	}
	n += int_str(buf + n, s.cpa_ok); buf[n++] = ' ';
	n += int_str(buf + n, s.cpa_n); buf[n++] = '\n';
	for (i = 0; i < s.cpa_n && i < CPA_MAX_ENTRIES; i++) {
		n += int_str(buf + n, s.cpa_proto[i]); buf[n++] = '/';
		n += int_str(buf + n, s.cpa_pow[i]); buf[n++] = '/';
		n += int_str(buf + n, s.cpa_maxpow[i]); buf[n++] = '/';
		n += int_str(buf + n, s.cpa_dynpow[i]);
		buf[n++] = (i + 1 == s.cpa_n) ? '\n' : ' ';
	}
	if (s.cpa_n == 0)
		buf[n++] = '\n';
	n += int_str(buf + n, (int)(g_chip & 0xfffULL)); buf[n++] = ' ';
	n += int_str(buf + n, (int)(g_cpa & 0xfffULL)); buf[n++] = '\n';
	return n;
}

static const struct kernel_param_ops stat_ops = { .get = stat_get };
module_param_cb(stat, &stat_ops, NULL, 0444);
MODULE_PARM_DESC(stat, "read-only: dry force_bad patch_cpa patch_over aborted plan writes bak | "
		       "pps vot cpa fp_ok fp_fail fp_bits | seen_cb seen_cpa | offsets | config | "
		       "limits | high[6] | votable | puc ok n rows hit + soc samples | cpa table");

/* ---------------------------------------------------------------- init */

static bool mon_reg, cpa_reg;

static int __init pps55w_rw_init(void)
{
	int ret;

	g_snap.votable_off = -1;
	g_snap.max_idx = -1;
	ret = register_kprobe(&mon_kp);
	mon_reg = (ret == 0);
	pr_info("pps55w_rw: register mon_kp -> %d\n", ret);
	if (ret)
		return ret;
	ret = register_kprobe(&cpa_kp);
	cpa_reg = (ret == 0);
	pr_info("pps55w_rw: register cpa_kp -> %d\n", ret);
	pr_info("pps55w_rw: mode dry_run=%d force_bad_fp=%d patch_cpa=%d patch_over=%d\n",
		dry_run ? 1 : 0, force_bad_fp ? 1 : 0, patch_cpa ? 1 : 0, patch_over_limits ? 1 : 0);
	return 0;
}

static void __exit pps55w_rw_exit(void)
{
	if (cpa_reg)
		unregister_kprobe(&cpa_kp);
	if (mon_reg)
		unregister_kprobe(&mon_kp);
	rollback_all();
	pr_info("pps55w_rw: unloaded, restored_ok=%d restored_fail=%d\n",
		g_restored_ok, g_restored_fail);
}

module_init(pps55w_rw_init);
module_exit(pps55w_rw_exit);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Ace 5 Pro 55W PPS controlled reversible write PoC (Phase 4-A, dry_run default)");
MODULE_AUTHOR("menghua research");
MODULE_VERSION("0.4");
