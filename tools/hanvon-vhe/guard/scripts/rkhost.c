// SPDX-License-Identifier: GPL-2.0
/* RK3566 single-GIC DT only. No ownership transfer of host IRQ mappings. */
#include <linux/clocksource.h>
#include <linux/of_address.h>
#include <linux/of_irq.h>
#include <linux/irqchip/arm-gic-common.h>
#include <clocksource/arm_arch_timer.h>

static u64 rk_read_cycles(const struct cyclecounter *cc)
{
	return arch_timer_read_counter();
}

int rk_timer_info(struct arch_timer_kvm_info *info)
{
	static struct cyclecounter cc = {
		.read = rk_read_cycles,
		.mask = CLOCKSOURCE_MASK(56),
	};
	struct device_node *np;
	u32 rate = arch_timer_get_rate();
	int irq;

	if (!rate || !arch_timer_read_counter)
		return -ENODEV;
	np = of_find_compatible_node(NULL, NULL, "arm,armv8-timer");
	if (!np)
		return -ENODEV;
	irq = of_device_is_available(np) ?
		of_irq_get(np, ARCH_TIMER_VIRT_PPI) : -ENODEV;
	of_node_put(np);
	if (irq <= 0)
		return irq ? irq : -ENXIO;
	clocks_calc_mult_shift(&cc.mult, &cc.shift, rate, NSEC_PER_SEC, 600);
	if (!cc.mult)
		return -ERANGE;
	timecounter_init(&info->timecounter, &cc, arch_timer_read_counter());
	info->virtual_irq = irq;
	return 0;
}

int rk_gic_info(struct gic_kvm_info *info)
{
	struct device_node *np;
	int irq;

	np = of_find_compatible_node(NULL, NULL, "arm,gic-v3");
	if (!np)
		return -ENODEV;
	irq = of_device_is_available(np) ? of_irq_get(np, 0) : -ENODEV;
	of_node_put(np);
	if (irq <= 0)
		return irq ? irq : -ENXIO;
	/* GICv3 system registers only. No GICV window or direct vLPI. */
	*info = (struct gic_kvm_info){ .type = GIC_V3, .maint_irq = irq };
	return 0;
}
