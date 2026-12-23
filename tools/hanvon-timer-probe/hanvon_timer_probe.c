// SPDX-License-Identifier: GPL-2.0
/* Synchronous host-only test. No perf registration, IRQ masking or EL2 access. */
#include <linux/module.h>
#include <linux/hrtimer.h>
#include <linux/workqueue.h>
#include <linux/sched.h>
#include <linux/delay.h>
#include <linux/interrupt.h>

#define SAMPLES 16
#define GRACE_NS 500000LL
#define POLL_LIMIT 200000U

struct measurement {
    struct hrtimer timer;
    bool fired;
    int cpu;
    bool hardirq;
    s64 timestamp;
};

static enum hrtimer_restart tick(struct hrtimer *timer)
{
    struct measurement *m = container_of(timer, struct measurement, timer);

    m->timestamp = ktime_get_ns();
    m->cpu = raw_smp_processor_id();
    m->hardirq = !!in_irq();
    smp_store_release(&m->fired, true);
    return HRTIMER_NORESTART;
}

static int sample(int cpu, unsigned int us, s64 *late)
{
    struct measurement m;
    unsigned int polls = 0;
    s64 deadline;
    int ret = 0;

    if (irqs_disabled() || !preemptible())
        return -EPERM;
    hrtimer_init_on_stack(&m.timer, CLOCK_MONOTONIC, HRTIMER_MODE_ABS);
    m.timer.function = tick;
    m.fired = false;
    preempt_disable();
    if (raw_smp_processor_id() != cpu || !hrtimer_is_hres_active(&m.timer)) {
        ret = -ENODEV;
        goto out;
    }
    deadline = ktime_get_ns() + us * 1000LL;
    hrtimer_start(&m.timer, ns_to_ktime(deadline), HRTIMER_MODE_ABS_PINNED);
    while (!smp_load_acquire(&m.fired)) {
        if (++polls >= POLL_LIMIT || ktime_get_ns() >= deadline + GRACE_NS) {
            ret = -ETIMEDOUT;
            break;
        }
        cpu_relax();
    }
    if (!ret) {
        *late = m.timestamp - deadline;
        if (m.cpu != cpu || !m.hardirq || *late < 0)
            ret = -EIO;
        else if (*late >= GRACE_NS)
            ret = -ETIMEDOUT;
    }
out:
    preempt_enable();
    hrtimer_cancel(&m.timer);
    destroy_hrtimer_on_stack(&m.timer);
    return ret;
}

static long measure_cpu(void *arg)
{
    static const unsigned int budgets[] = {100, 500, 1000};
    int cpu = *(int *)arg;
    unsigned int i, j;

    for (i = 0; i < ARRAY_SIZE(budgets); i++) {
        s64 peak = 0, total = 0;

        for (j = 0; j < SAMPLES; j++) {
            s64 late = 0;
            int ret = sample(cpu, budgets[i], &late);

            if (ret) {
                pr_err("hanvon_timer: cpu=%d us=%u sample=%u err=%d late_ns=%lld\n",
                       cpu, budgets[i], j, ret, late);
                return ret;
            }
            peak = max(peak, late);
            total += late;
            usleep_range(2000, 3000);
        }
        pr_info("hanvon_timer: cpu=%d us=%u n=%d avg_late_ns=%lld max_late_ns=%lld\n",
                cpu, budgets[i], SAMPLES, total / SAMPLES, peak);
    }
    return 0;
}

static int __init timer_probe_init(void)
{
    int cpu;

    for_each_possible_cpu(cpu) {
        long ret = work_on_cpu_safe(cpu, measure_cpu, &cpu);

        if (ret)
            return ret;
    }
    pr_info("hanvon_timer: host test complete\n");
    return 0;
}

static void __exit timer_probe_exit(void) {}
module_init(timer_probe_init);
module_exit(timer_probe_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Hanvon ARM64 host pinned timer latency probe");
