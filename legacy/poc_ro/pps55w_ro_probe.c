// SPDX-License-Identifier: GPL-2.0
/*
 * pps55w_ro_probe.c — 一加 Ace 5 Pro（PKR110）55W PPS 免改 DTBO 预研
 * Phase 3-A：100% 只读探针（零目标内存写入）
 *
 * 本模块只做三件事：
 *   1) 在 oplus_chg_v2.ko 的四个符号上注册 kprobe（按符号名，不查 kallsyms 地址）；
 *   2) 从入口寄存器取出 chip / votable / cpa 指针，做有界只读快照
 *      （锚点搜索 + ≥4 字段白名单强指纹，失败即打印 FP_FAIL 并放弃）；
 *   3) 通过 /sys/module/pps55w_ro_probe/parameters/stat 输出纯文本快照。
 *
 * 硬约束：
 *   - 不写任何 OPLUS 内核对象（chip / votable / cpa / puc_strategy），
 *     源码中所有目标内存访问都是 READ_ONCE；
 *   - 外部符号严格落在 GKI 6.6 的 11 符号预算内（与 cvchg.c 同集合）：
 *     __stack_chk_fail / _printk / alt_cb_patch_nops / kstrtoint / memcpy / memset /
 *     module_layout / param_ops_bool / param_ops_int / register_kprobe / unregister_kprobe；
 *   - 不使用 mutex / kmalloc / workqueue / kretprobe / kallsyms_lookup_name / strncmp；
 *   - 自旋锁用 local_irq_save + atomic_cmpxchg_acquire / atomic_set_release 内联实现，
 *     日志全部移出关中断临界区。
 *
 * 勘误（相对 Phase 2 报告）：
 *   - chip->pps_curr_votable 是 64 位指针，改为在 chip+0x00..0x200 窗口内按 8 字节对齐
 *     搜索 *(u64 *) == votable，不再硬编码 +0x0d0、不再按 u32 比对；
 *   - config 的 target_vbus_mv(+0x000) 与 curr_max_ma(+0x008) 相隔 8 字节（非 +0x004）；
 *   - limits 相对偏移以 Phase 1 split-BTF 为准：temp_num=+0x4c、high_current0=+0x88、
 *     hw_vbat=+0xc4、warm_vbat=+0xc8、timeout_oplus=+0xdc、ibat_over=+0xe0/+0xe4；
 *   - 回调本身运行在 vote() 已持 vote_lock 的上下文，本模块绝不再取锁、绝不再写 votes[]。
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

#define CHIP_ANCHOR_LO		0x000U	/* votable 指针搜索窗口 */
#define CHIP_ANCHOR_HI		0x200U
#define CHIP_CFG_LO		0x800U	/* config 扫描窗口（当前 0x888），收紧到 0x980 */
#define CHIP_CFG_HI		0x980U	/* 最远读 chip+0x97c+8+4 = 0x988，严格 < CHIP_SIZE */
#define CHIP_SIZE		0xcb0U	/* sizeof(struct oplus_pps)（Phase 1 split-BTF） */
#define CFG_TO_LIMITS		0xb0U	/* limits = cfg + 0xb0（当前 0x938） */
#define CHIP_STRATEGY_OFF	0x7f0U	/* chip->third_curve_strategy */
#define CHIP_MON_WORK_OFF	0x190U	/* monitor_work 相对 chip 的偏移（兜底用） */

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

#define CPA_PRIO_TABLE		0x32cU
#define CPA_PRIO_STRIDE		0x10U
#define CPA_MAX_ENTRIES		6

#define PUC_SOC_CURVES		0x010U
#define PUC_TEMP_STRIDE		0x10U

#define KERN_VA_MIN		0xffff000000000000ULL

/* ---------------------------------------------------------------- 参数 */

static bool force_bad_fp;	/* 1 = 故意把 cfg_off +4，验证指纹门禁 */
module_param(force_bad_fp, bool, 0644);
MODULE_PARM_DESC(force_bad_fp, "1 = simulate OTA drift (cfg_off +4) to test FP gate");

static bool mon_probe = 1;	/* 1 = 允许 monitor_work 兜底触发 */
module_param(mon_probe, bool, 0644);
MODULE_PARM_DESC(mon_probe, "1 = allow oplus_pps_monitor_work as fallback trigger");

/* ---------------------------------------------------------------- 计数 */

static atomic_t g_seen_cb = ATOMIC_INIT(0);
static atomic_t g_seen_pdo = ATOMIC_INIT(0);
static atomic_t g_seen_mon = ATOMIC_INIT(0);
static atomic_t g_seen_cpa = ATOMIC_INIT(0);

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

static int hex_str(char *buf, u32 v)
{
	static const char hx[] = "0123456789abcdef";
	int n = 0, i;

	buf[n++] = '0';
	buf[n++] = 'x';
	for (i = 7; i >= 0; i--)
		buf[n++] = hx[(v >> (i * 4)) & 0xfU];
	return n;
}

/* 指针值域校验（不要求对齐）：用于读 .rodata 字符串（如 "MAX_VOTER"） */
static inline int kptr_valid(u64 p)
{
	if (p < KERN_VA_MIN)
		return 0;
	if (p >= (u64)-4096LL)	/* 拦截 ERR_PTR / -errno 区间 */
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

/* 有界内核字符串比较：不引入 strncmp，最多读 max 字节（调用方保证 lit 长度 >= max） */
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
	int pps_valid;		/* chip/config/limits/strategy 已采样 */
	int vot_valid;		/* votable（num_votes/MAX_VOTER/eff/force_active）已采样 */
	int cpa_valid;		/* cpa protocol_prio_table 已采样 */
	int fp_ok, fp_fail, fp_bits;
	int seen_cb, seen_pdo, seen_mon, seen_cpa;

	int votable_off, cfg_off, limits_off;

	int nvotes, max_idx, max_en, max_val, eff, force_active;

	int cfg_vbus, cfg_cur, cfg_p75, cfg_p85;

	int lim_temp_num, lim_normal, lim_over, lim_hw_vbat, lim_warm_vbat;
	int lim_tmo, lim_ibat_third, lim_ibat_oplus;
	int high[6];

	int strat_ok, puc_ok, puc_num;
	int puc_vbus[2], puc_vbat[2], puc_ibus[2];

	int cpa_ok, cpa_n;
	int cpa_proto[CPA_MAX_ENTRIES], cpa_pow[CPA_MAX_ENTRIES], cpa_maxpow[CPA_MAX_ENTRIES];
};

static struct ro_snap g_snap;
static u64 g_chip;
static u64 g_cpa;

/*
 * 取一次只读快照。调用者已持有 g_lock（irq 关闭）。
 * 返回：1 = 成功写入快照；-1 = 指纹不匹配；0 = 条件不足（未做判定）。
 * 注意：本函数只读，不写 chip/votable/cpa 任何字节。
 */
static int take_snap(u64 chip, u64 votable)
{
	int i, k, hits = 0, cfg = -1, lim, vot_off = -1;
	u32 v;
	u64 p, tc, rows;

	if (!kaddr_valid(chip))
		return 0;

	/* 第一重锚点（仅当调用方给出 votable 时）：chip+0x00..0x200 内 8 字节对齐搜索 */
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

	/* 负向自测开关：模拟 OTA 漂移 */
	if (force_bad_fp)
		cfg += 4;
	if (rd32(chip + (u64)cfg) != 11000U)
		return -1;
	v = rd32(chip + (u64)cfg + 8U);
	if (v != 3000U && v != 5000U)
		return -1;

	lim = cfg + (int)CFG_TO_LIMITS;
	if (lim + 0xe8 > (int)CHIP_SIZE)	/* limits 0xe8 字节，必须落在 chip 对象内 */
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

	/* 锚点命中后才写入 */
	if (vot_off >= 0)
		g_snap.votable_off = vot_off;

	/* 指纹通过：记录 config / limits 实值（只读） */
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

	/* third_curve_strategy（chip+0x7f0）→ puc_strategy → soc_curves[0].temp_curves[0..1] */
	p = rd64(chip + CHIP_STRATEGY_OFF);
	if (kaddr_valid(p)) {
		g_snap.strat_ok = 1;
		g_snap.puc_ok = 1;
		for (k = 0; k < 2; k++) {
			tc = p + PUC_SOC_CURVES + (u64)(PUC_TEMP_STRIDE * k);
			rows = rd64(tc);
			g_snap.puc_num = (int)rd32(tc + 8U);
			if (kaddr_valid(rows) && g_snap.puc_num >= 1 && g_snap.puc_num <= 64) {
				g_snap.puc_vbus[k] = (int)rd32(rows);
				g_snap.puc_vbat[k] = (int)rd32(rows + 4U);
				g_snap.puc_ibus[k] = (int)rd32(rows + 8U);
			}
		}
	}

	g_chip = chip;
	g_snap.fp_ok = 1;
	g_snap.pps_valid = 1;
	return 1;
}

/* ---------------------------------------------------------------- kprobe */

/* 返回：1 = 本次成功快照；-1 = 指纹失败（仅首次）；0 = 无动作 */
static int capture_pps(u64 chip, u64 votable)
{
	unsigned long flags;
	int r = 0;

	if (READ_ONCE(g_snap.pps_valid))
		return 0;
	if (!snap_lock(&flags))
		return 0;
	if (!g_snap.pps_valid) {
		r = take_snap(chip, votable);
		if (r < 0) {
			if (!g_snap.fp_fail) {
				g_snap.fp_fail = 1;
				r = -1;
			} else {
				r = 0;
			}
		}
	}
	snap_unlock(flags);
	return r;
}

/* 只读填充 votable 字段（调用者持锁；votable 已通过锚点校验） */
static void take_vot_fields(u64 votable)
{
	int i, n;
	u64 p;

	n = (int)rd32(votable + VOT_NUM);
	if (n < 1 || n > VOT_MAX_CLIENTS)
		n = 0;
	g_snap.nvotes = n;
	for (i = 0; i < n; i++) {
		p = rd64(votable + VOT_CLIENT_STRS + (u64)(8 * i));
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
}

/*
 * 第一重锚点 + votable 只读采样。
 * 即使 pps_valid 已置位（pdo/mon 先触发），仍可独立补采一次 votable。
 */
static int capture_vot(u64 chip, u64 votable)
{
	unsigned long flags;
	u64 base = chip;
	int off = -1, i, r = 0;

	if (READ_ONCE(g_snap.vot_valid))
		return 0;
	if (!kptr_valid(votable))
		return 0;
	if (!snap_lock(&flags))
		return 0;
	if (!g_snap.vot_valid) {
		if (kaddr_valid(g_chip))
			base = g_chip;
		if (kaddr_valid(base)) {
			for (i = (int)CHIP_ANCHOR_LO; i < (int)CHIP_ANCHOR_HI; i += 8) {
				if (rd64(base + (u64)i) == votable) {
					off = i;
					break;
				}
			}
		}
		if (off >= 0) {
			g_snap.votable_off = off;
			take_vot_fields(votable);
			g_snap.vot_valid = 1;
			r = 1;
		}
	}
	snap_unlock(flags);
	return r;
}

static int cb_pre(struct kprobe *kp, struct pt_regs *regs)
{
	u64 votable = (u64)regs->regs[0];	/* x0 = struct votable * */
	u64 chip = (u64)regs->regs[1];		/* x1 = data = struct oplus_pps * */
	int r, rv;

	(void)kp;
	atomic_inc(&g_seen_cb);
	r = capture_pps(chip, votable);
	rv = capture_vot(chip, votable);
	if (r > 0)
		pr_info("pps55w_ro: pps snapshot taken from curr_vote_callback\n");
	else if (r < 0)
		pr_warn("pps55w_ro: FP_FAIL at curr_vote_callback\n");
	if (rv > 0)
		pr_info("pps55w_ro: votable snapshot taken from curr_vote_callback\n");
	return 0;
}

static int pdo_pre(struct kprobe *kp, struct pt_regs *regs)
{
	u64 chip = (u64)regs->regs[0];		/* x0 = struct oplus_pps * */
	int r;

	(void)kp;
	atomic_inc(&g_seen_pdo);
	r = capture_pps(chip, 0);
	if (r > 0)
		pr_info("pps55w_ro: pps snapshot taken from pdo_set\n");
	else if (r < 0)
		pr_warn("pps55w_ro: FP_FAIL at pdo_set\n");
	return 0;
}

/*
 * monitor_work(struct work_struct *work)：work 在 chip+0x190，
 * 仅在尚无快照且 mon_probe=1 时用 x0-0x190 作为兜底 chip 候选；
 * 候选仍要过同一套指纹，不匹配即放弃（不做任何写入）。
 */
static int mon_pre(struct kprobe *kp, struct pt_regs *regs)
{
	u64 work = (u64)regs->regs[0];
	u64 chip;
	int r;

	(void)kp;
	atomic_inc(&g_seen_mon);
	if (!mon_probe || READ_ONCE(g_snap.pps_valid))
		return 0;
	if (work <= CHIP_MON_WORK_OFF)
		return 0;
	chip = work - CHIP_MON_WORK_OFF;
	r = capture_pps(chip, 0);
	if (r > 0)
		pr_info("pps55w_ro: pps snapshot taken from monitor_work\n");
	else if (r < 0)
		pr_warn("pps55w_ro: FP_FAIL at monitor_work\n");
	return 0;
}

/* 只读填充 cpa protocol_prio_table（调用者持锁） */
static void take_cpa_fields(u64 cpa)
{
	int i;

	g_snap.cpa_ok = 1;
	for (i = 0; i < CPA_MAX_ENTRIES; i++) {
		u64 e = cpa + CPA_PRIO_TABLE + (u64)(CPA_PRIO_STRIDE * i);
		int pr = (int)rd32(e);

		if (pr < 1 || pr > 6)
			break;
		g_snap.cpa_proto[i] = pr;
		g_snap.cpa_pow[i] = (int)rd32(e + 4U);
		g_snap.cpa_maxpow[i] = (int)rd32(e + 8U);
		g_snap.cpa_n = i + 1;
	}
	g_snap.cpa_valid = 1;
}

/* cpa 只读采样：不依赖 take_snap 的调用顺序 */
static void capture_cpa(u64 cpa)
{
	unsigned long flags;

	if (!kaddr_valid(cpa))
		return;
	if (READ_ONCE(g_snap.cpa_valid))
		return;
	if (snap_lock(&flags)) {
		if (!g_snap.cpa_valid) {
			g_cpa = cpa;
			take_cpa_fields(cpa);
		}
		snap_unlock(flags);
	}
}

static int cpa_pre(struct kprobe *kp, struct pt_regs *regs)
{
	u64 cpa = (u64)regs->regs[0];		/* x0 = struct oplus_cpa * */

	(void)kp;
	atomic_inc(&g_seen_cpa);
	capture_cpa(cpa);
	return 0;
}

static struct kprobe cb_kp = {
	.symbol_name = "oplus_pps_curr_vote_callback",
	.pre_handler = cb_pre,
};
static struct kprobe pdo_kp = {
	.symbol_name = "oplus_pps_pdo_set",
	.pre_handler = pdo_pre,
};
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
	s.max_idx = -1;
	if (snap_lock(&flags)) {
		memcpy(&s, &g_snap, sizeof(s));
		snap_unlock(flags);
	}
	s.seen_cb = atomic_read(&g_seen_cb);
	s.seen_pdo = atomic_read(&g_seen_pdo);
	s.seen_mon = atomic_read(&g_seen_mon);
	s.seen_cpa = atomic_read(&g_seen_cpa);

	n += int_str(buf + n, s.pps_valid); buf[n++] = ' ';
	n += int_str(buf + n, s.vot_valid); buf[n++] = ' ';
	n += int_str(buf + n, s.cpa_valid); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_ok); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_fail); buf[n++] = ' ';
	n += int_str(buf + n, s.fp_bits); buf[n++] = '\n';

	n += int_str(buf + n, s.seen_cb); buf[n++] = ' ';
	n += int_str(buf + n, s.seen_pdo); buf[n++] = ' ';
	n += int_str(buf + n, s.seen_mon); buf[n++] = ' ';
	n += int_str(buf + n, s.seen_cpa); buf[n++] = '\n';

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

	n += int_str(buf + n, s.strat_ok); buf[n++] = ' ';
	n += int_str(buf + n, s.puc_ok); buf[n++] = ' ';
	n += int_str(buf + n, s.puc_num); buf[n++] = ' ';
	for (i = 0; i < 2; i++) {
		n += int_str(buf + n, s.puc_vbus[i]); buf[n++] = '/';
		n += int_str(buf + n, s.puc_vbat[i]); buf[n++] = '/';
		n += int_str(buf + n, s.puc_ibus[i]);
		buf[n++] = (i == 1) ? '\n' : ' ';
	}

	n += int_str(buf + n, s.cpa_ok); buf[n++] = ' ';
	n += int_str(buf + n, s.cpa_n); buf[n++] = '\n';
	for (i = 0; i < s.cpa_n && i < CPA_MAX_ENTRIES; i++) {
		n += int_str(buf + n, s.cpa_proto[i]); buf[n++] = '/';
		n += int_str(buf + n, s.cpa_pow[i]); buf[n++] = '/';
		n += int_str(buf + n, s.cpa_maxpow[i]);
		buf[n++] = (i + 1 == s.cpa_n) ? '\n' : ' ';
	}

	n += hex_str(buf + n, (u32)(g_chip & 0xfffULL)); buf[n++] = ' ';
	n += hex_str(buf + n, (u32)(g_cpa & 0xfffULL)); buf[n++] = '\n';
	return n;
}

static const struct kernel_param_ops stat_ops = { .get = stat_get };
module_param_cb(stat, &stat_ops, NULL, 0444);
MODULE_PARM_DESC(stat, "read-only snapshot: pps_valid vot_valid cpa_valid fp_ok fp_fail fp_bits | seen cb pdo mon cpa | "
		       "offsets votable cfg limits | config vbus cur p75 p85 | "
		       "limits temp_num normal over hw_vbat warm_vbat tmo ibat3 ibatp | "
		       "high[6] | votable n idx en val eff force | strategy ok puc num rows | cpa");

/* ---------------------------------------------------------------- init */

static bool cb_reg, pdo_reg, mon_reg, cpa_reg;

static int __init pps55w_ro_init(void)
{
	int ret;

	g_snap.votable_off = -1;
	g_snap.max_idx = -1;

	ret = register_kprobe(&cb_kp);
	cb_reg = (ret == 0);
	pr_info("pps55w_ro: register cb_kp -> %d\n", ret);
	if (ret)
		return ret;
	ret = register_kprobe(&pdo_kp);
	pdo_reg = (ret == 0);
	pr_info("pps55w_ro: register pdo_kp -> %d\n", ret);
	ret = register_kprobe(&mon_kp);
	mon_reg = (ret == 0);
	pr_info("pps55w_ro: register mon_kp -> %d\n", ret);
	ret = register_kprobe(&cpa_kp);
	cpa_reg = (ret == 0);
	pr_info("pps55w_ro: register cpa_kp -> %d\n", ret);
	return 0;
}

static void __exit pps55w_ro_exit(void)
{
	if (cpa_reg)
		unregister_kprobe(&cpa_kp);
	if (mon_reg)
		unregister_kprobe(&mon_kp);
	if (pdo_reg)
		unregister_kprobe(&pdo_kp);
	if (cb_reg)
		unregister_kprobe(&cb_kp);
	pr_info("pps55w_ro: unloaded\n");
}

module_init(pps55w_ro_init);
module_exit(pps55w_ro_exit);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Ace 5 Pro 55W PPS read-only probe (Phase 3-A, zero target writes)");
MODULE_AUTHOR("menghua research");
MODULE_VERSION("0.1");
