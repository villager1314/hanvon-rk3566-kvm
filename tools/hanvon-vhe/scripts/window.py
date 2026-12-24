from pathlib import Path
def sub(s,a,b):
 assert s.count(a)==1,(a,s.count(a))
 return s.replace(a,b)
p=Path('port/v/kvm_main.c')
s=p.read_text()
i=s.index('/*\n * Switches to specified vcpu')
j=s.index('/* TODO: merge',i)
s=s[:i]+s[j:]
i=s.index('static inline\nstruct kvm_vcpu *preempt_notifier_to_vcpu')
s=s[:i]+s[s.index('int kvm_init(',i):]
for pat in ['static __read_mostly struct preempt_ops kvm_preempt_ops;', '	preempt_notifier_inc();','	preempt_notifier_dec();','	preempt_notifier_init(&vcpu->preempt_notifier, &kvm_preempt_ops);','	kvm_preempt_ops.sched_in = kvm_sched_in;', '	kvm_preempt_ops.sched_out = kvm_sched_out;']:
 s=sub(s,pat+'\n','')
p.write_text(s)
p=Path('port/v/arm/arm.c')
s=p.read_text()
s=sub(s,'	vcpu_load(vcpu);\n','')
s=sub(s,'	vcpu_put(vcpu);\n','')
s=sub(s,'		kernel_neon_begin();','''		/* CPU ownership ends before every reschedule or sleep. */
		if (WARN_ON_ONCE(!is_kernel_in_hyp_mode() || !has_vhe())) {
			preempt_enable();
			ret = -ENODEV;
			break;
		}
		kvm_arch_vcpu_load(vcpu, smp_processor_id());
		kernel_neon_begin();''')
s=sub(s,'			local_irq_enable();\n			preempt_enable();\n			continue;', '''			local_irq_enable();
			kvm_arch_vcpu_put(vcpu);
			preempt_enable();
			continue;''')
s=sub(s,'		handle_exit_early(vcpu, run, ret);','''		handle_exit_early(vcpu, run, ret);
		kvm_arch_vcpu_put(vcpu);''')
i=s.index('	kvm_timer_schedule(vcpu);')
j=s.index('void kvm_arch_vcpu_unblocking',i)
s=s[:i]+'''	/* VGIC put has already copied VMCR and APRs before WFI. */
	WARN_ON_ONCE(vcpu->cpu != -1);
	kvm_timer_schedule(vcpu);
}

'''+s[j:]
p.write_text(s)
p=Path('port/v/arm/arch_timer.c')
s=p.read_text()
s=sub(s,'	vtimer_restore_state(vcpu);\n\n	soft_timer_cancel(&timer->bg_timer, &timer->expired);','''	/* Do not load hardware from a preemptible wakeup path. */
	soft_timer_cancel(&timer->bg_timer, &timer->expired);''')
p.write_text(s)
# WFI/MMIO run with CPU state already released. Track the software caller by task.
p=Path('port/v/arm/vgic/vgic-mmio.c')
s=p.read_text()
i=s.index('/*\n * This function will return the VCPU')
j=s.index('/* Must be called',i)
p.write_text(s[:i]+'''/* Software exits can migrate. Scope this identity to handle_exit(). */
struct rk_exit_context {
	struct list_head link;
	struct task_struct *task;
	struct kvm_vcpu *vcpu;
};
static LIST_HEAD(rk_exits);
static DEFINE_SPINLOCK(rk_exit_lock);

int rk_handle_exit(struct kvm_vcpu *vcpu, struct kvm_run *run, int code)
{
	struct rk_exit_context ctx = { .task = current, .vcpu = vcpu };
	int rc;

	spin_lock(&rk_exit_lock);
	list_add(&ctx.link, &rk_exits);
	spin_unlock(&rk_exit_lock);
	rc = handle_exit(vcpu, run, code);
	spin_lock(&rk_exit_lock);
	list_del(&ctx.link);
	spin_unlock(&rk_exit_lock);
	return rc;
}

static struct kvm_vcpu *vgic_get_mmio_requester_vcpu(void)
{
	struct rk_exit_context *ctx;
	struct kvm_vcpu *found = NULL;

	spin_lock(&rk_exit_lock);
	list_for_each_entry(ctx, &rk_exits, link) {
		if (ctx->task == current) {
			found = ctx->vcpu;
			break;
		}
	}
	spin_unlock(&rk_exit_lock);
	return found;
}

'''+s[j:])
p=Path('port/v/arm/arm.c')
s=sub(p.read_text(),'ret = handle_exit(vcpu, run, ret);','ret = rk_handle_exit(vcpu, run, ret);')
p.write_text(s)
p=Path('arch/arm64/include/asm/kvm_host.h')
s=p.read_text()
i=s.index('int handle_exit(')
p.write_text(s[:i]+'int rk_handle_exit(struct kvm_vcpu *, struct kvm_run *, int);\n'+s[i:])
for f in ['include/kvm/arm_arch_timer.h','include/kvm/arm_vgic.h','port/v/arm/vgic/vgic.c','port/v/arm/arch_timer.c']:
 p=Path(f);s=p.read_text()
 s=s.replace('(*get_input_level)(int ', '(*get_input_level)(struct kvm_vcpu *, int ')
 s=s.replace('irq->get_input_level(irq->intid)', 'irq->get_input_level(irq->target_vcpu, irq->intid)')
 s=s.replace('kvm_arch_timer_get_input_level(int vintid)','kvm_arch_timer_get_input_level(struct kvm_vcpu *vcpu, int vintid)')
 s=s.replace('	struct kvm_vcpu *vcpu = kvm_arm_get_running_vcpu();\n	struct arch_timer_context *timer;', '	struct arch_timer_context *timer;\n\n	if (WARN_ON_ONCE(!vcpu))\n		return false;')
 p.write_text(s)
