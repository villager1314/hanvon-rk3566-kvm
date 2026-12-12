#include <linux/module.h>
#include <linux/perf_event.h>
#include <linux/pid.h>
#include <linux/sched/task.h>

static int tid;
module_param(tid, int, 0444);
static struct task_struct *target;
static struct perf_event *event;
static struct pmu probe;
static int event_cookie;
static atomic64_t adds[NR_CPUS], dels[NR_CPUS], foreign;

static int accept_event(struct perf_event *e)
{
    if (e->attr.type != probe.type)
        return -ENOENT;
    if (e->overflow_handler_context != &event_cookie || e->hw.target != target || !e->attr.pinned || e->attr.config)
        return -EINVAL;
    return 0;
}

static int count_add(struct perf_event *e, int flags)
{
    if (current == target)
        atomic64_inc(&adds[raw_smp_processor_id()]);
    else
        atomic64_inc(&foreign);
    return 0;
}

static void count_del(struct perf_event *e, int flags)
{
    if (current == target)
        atomic64_inc(&dels[raw_smp_processor_id()]);
    else
        atomic64_inc(&foreign);
}

static void noop_flags(struct perf_event *e, int flags) {}
static void noop_overflow(struct perf_event *e, struct perf_sample_data *data,
                          struct pt_regs *regs) {}
static void noop_read(struct perf_event *e) {}

static struct pmu probe = {
    /* Only the privately tagged kernel event is accepted. */
    .task_ctx_nr = perf_sw_context,
    .event_init = accept_event,
    .add = count_add, .del = count_del,
    .start = noop_flags, .stop = noop_flags, .read = noop_read,
};

static int __init probe_init(void)
{
    struct perf_event_attr attr = { .size = sizeof(attr), .pinned = 1 };
    struct pid *pid;
    int ret;
    if (tid <= 0)
        return -EINVAL;
    pid = find_get_pid(tid);
    if (!pid)
        return -ESRCH;
    target = get_pid_task(pid, PIDTYPE_PID);
    put_pid(pid);
    if (!target)
        return -ESRCH;
    ret = perf_pmu_register(&probe, "hanvon_sched_probe", -1);
    if (ret)
        goto drop_task;
    attr.type = probe.type;
    event = perf_event_create_kernel_counter(&attr, -1, target, noop_overflow, &event_cookie);
    if (!IS_ERR(event))
        return 0;
    ret = PTR_ERR(event);
    perf_pmu_unregister(&probe);
drop_task:
    put_task_struct(target);
    return ret;
}

static void __exit probe_exit(void)
{
    int cpu;
    perf_event_release_kernel(event);
    perf_pmu_unregister(&probe);
    for_each_possible_cpu(cpu)
        pr_info("hanvon_perf_probe tid=%d cpu=%d add=%lld del=%lld\n",
                tid, cpu, atomic64_read(&adds[cpu]), atomic64_read(&dels[cpu]));
    pr_info("hanvon_perf_probe other_context=%lld\n", atomic64_read(&foreign));
    put_task_struct(target);
}

module_init(probe_init);
module_exit(probe_exit);
MODULE_LICENSE("GPL");



