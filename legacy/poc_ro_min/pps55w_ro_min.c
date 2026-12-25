// SPDX-License-Identifier: GPL-2.0
/*
 * pps55w_ro_min.c — 一加 Ace 5 Pro（PKR110）55W PPS 免改 DTBO 预研
 * Phase 3-A2：最小隔离单探针（100% 只读，零目标内存写入）
 *
 * 与上一版（poc_ro/pps55w_ro_probe.c）相比：
 *   - 只保留 1 个 kprobe：oplus_pps_curr_vote_callback（x0=votable, x1=chip）；
 *   - 完全移除 pdo_set / monitor_work / cpa 三个探针；
 *   - 完全移除 chip+0x7f0 的 puc_strategy 解引用（等基础加载/卸载 5 轮全绿后再逐项加回）；
 *   - 只读：第一重锚点 + votable 快照 + config/limits 快照（窗口 0x800..0x980）；
 *   - 外部符号仍严格落在 GKI 6.6 11 符号白名单内。
 */
#include <linux/atomic.h>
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

#define LIM_TEMP_NUM		0x4cU
#define LIM_NORMAL_CUR		0x70U
#define LIM_HIGH_CUR0		0x88U
#define LIM_OVER_CUR		0xb4U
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

#define KERN_VA_MIN		0xffff000000000000ULL

/* ---------------------------------------------------------------- 参数 */

static bool force_bad_fp;	/* 1 = 故意把 cfg_off +4，验证指纹门禁 */
module_param(force_bad_fp, bool, 0644);
MODULE_PARM_DESC(force_bad_fp, "1 = simulate OTA drift (cfg_off +4) to test FP gate");

/* ---------------------------------------------------------------- 计数 */

static atomic_t g_seen_cb = ATOMIC_INIT(0);

/* ---------------------------------------------------------------- 小工具 */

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

/* 指针值域校验（不要求对齐）：用于读 .rodata 字符串 */
static inline int kptr_valid(u64 p)
{
	if (p < KERN_VA_MIN)
		return 0;
	if (p >= (u64)-4096LL)	/* 拦截 ERR_PTR / -errno */
		return 0;
	return 1;
}

/* 结构体/指针成员读取：必须 8 字节对齐 */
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

/* 有界内核字符串比较（不引入 strncmp） */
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

/* ---------------------------------------------------------------- 快照 */

struct ro_snap {
	int pps_valid, vot_valid;
	int fp_ok, fp_fail, fp_bits;
	int seen_cb;
	int votable_off, cfg_off, limits_off;
	int nvotes, max_idx, max_en, max_val, eff, force_active;
	int cfg_vbus, cfg_cur, cfg_p75, cfg_p85;
	int lim_temp_num, lim_normal, lim_over, lim_hw_vbat, lim_warm_vbat;
	int lim_tmo, lim_ibat_third, lim_ibat_oplus;
	int high[6];
};

static struct ro_snap g_snap;
static u64 g_chip;

/* 返回 1=成功；-1=指纹不匹配；0=条件不足。调用者持锁。只读。 */
static int take_snap(u64 chip, u64 votable)
{
	int i, hits = 0, cfg = -1, lim, vot_off = -1;
	u32 v;

	if (!kaddr_valid(chip))
		return 0;

	/* 第一重锚点：chip+0x00..0x200 内 8 字节对齐搜索 votable 指针 */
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

	/* 第二重：config 扫描 —— target_vbus_mv==11000 且 +8 处 curr_max_ma∈{3000,5000} */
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
	if (lim + 0xe8 > (int)CHIP_SIZE)	/* limits 0xe8 字节必须在 chip 对象内 */
		return -1;

	/* 第三重：limits 强指纹（≥4 字段命中才放行） */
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

	g_chip = chip;
	g_snap.fp_ok = 1;
	g_snap.pps_valid = 1;
	return 1;
}

/* votable 只读采样；返回 1=成功；0=无动作。调用者持锁。 */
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

/* ---------------------------------------------------------------- kprobe */

static int cb_pre(struct kprobe *kp, struct pt_regs *regs)
{
	u64 votable = (u64)regs->regs[0];	/* x0 = struct votable * */
	u64 chip = (u64)regs->regs[1];		/* x1 = data = struct oplus_pps * */
	unsigned long flags;
	int r = 0;

	(void)kp;
	atomic_inc(&g_seen_cb);
	if (!snap_lock(&flags))
		return 0;
	if (!g_snap.pps_valid) {
		r = take_snap(chip, votable);
		if (r < 0 && !g_snap.fp_fail)
			g_snap.fp_fail = 1;
	}
	if (!g_snap.vot_valid)
		r = take_vot(votable);
	snap_unlock(flags);
	if (r > 0)
		pr_info("pps55w_ro_min: snapshot taken\n");
	else if (r < 0)
		pr_warn("pps55w_ro_min: FP_FAIL\n");
	return 0;
}

static struct kprobe cb_kp = {
	.symbol_name = "oplus_pps_curr_vote_callback",
	.pre_handler = cb_pre,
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
	s.seen_cb = atomic_read(&g_seen_cb);

	n += int_str(buf + n, s.pps_valid); buf[n++] = ' ';
	n += int_str(buf + n, s.vot_valid); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_ok); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_fail); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_bits); buf[n++] = '\n';
	n += int_str(buf + n, s.seen_cb); buf[n++] = '\n';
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
	n += int_str(buf + n, (int)(g_chip & 0xfffULL)); buf[n++] = '\n';
	return n;
}

static const struct kernel_param_ops stat_ops = { .get = stat_get };
module_param_cb(stat, &stat_ops, NULL, 0444);
MODULE_PARM_DESC(stat, "read-only: pps_valid vot_valid fp_ok fp_fail fp_bits | seen_cb | "
		       "votable_off cfg_off limits_off | config vbus cur p75 p85 | "
		       "limits temp_num normal over hw_vbat warm_vbat tmo ibat3 ibatp | "
		       "high[6] | votable n idx en val eff force | chip_lo12");

/* ---------------------------------------------------------------- init */

static bool cb_reg;

static int __init pps55w_ro_min_init(void)
{
	int ret;

	g_snap.votable_off = -1;
	g_snap.max_idx = -1;
	ret = register_kprobe(&cb_kp);
	cb_reg = (ret == 0);
	pr_info("pps55w_ro_min: register cb_kp -> %d\n", ret);
	return ret;
}

static void __exit pps55w_ro_min_exit(void)
{
	if (cb_reg)
		unregister_kprobe(&cb_kp);
	pr_info("pps55w_ro_min: unloaded\n");
}

module_init(pps55w_ro_min_init);
module_exit(pps55w_ro_min_exit);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Ace 5 Pro 55W PPS minimal read-only probe (Phase 3-A2)");
MODULE_AUTHOR("menghua research");
MODULE_VERSION("0.2");
