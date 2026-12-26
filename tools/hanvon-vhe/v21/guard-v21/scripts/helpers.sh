set -eu
# Reuse same-tree ESR descriptions and bad-PUD cleanup.
{ echo '#include <linux/mm.h>'; echo '#include <asm/esr.h>'; sed -n '566,610p' arch/arm64/kernel/traps.c; sed -n '32,36p' mm/pgtable-generic.c; } >port/local_helpers.c
echo 'kvm-y += local_helpers.o' >>port/Makefile
# Use the per-task reschedule API for the active KVM_RUN thread.
python3 - <<'PY'
from pathlib import Path
p=Path('port/v/kvm_main.c')
s=p.read_text()
assert s.count('smp_send_reschedule(cpu);')==1
s=s.replace('if (kvm_arch_vcpu_should_kick(vcpu))\n\t\t\tsmp_send_reschedule(cpu);','''if (kvm_arch_vcpu_should_kick(vcpu)) {
			struct task_struct *runner;
			struct pid *pid;

			rcu_read_lock();
			pid = rcu_dereference(vcpu->pid);
			runner = pid ? pid_task(pid, PIDTYPE_PID) : NULL;
			if (runner)
				kick_process(runner);
			rcu_read_unlock();
		}''')
assert 'smp_send_reschedule(cpu);' not in s
p.write_text(s)
PY
# The linear map base is a conservative lower bound for the RAM layout.
sed -i 's/phys_to_virt(memblock_start_of_DRAM())/phys_to_virt(PHYS_OFFSET)/' port/a/va_layout.c
# Use the exported arm64 D-cache clean + I-cache invalidation on kernel mappings.
sed -i 's/^		invalidate_icache_range((unsigned long)va,/		__flush_icache_range((unsigned long)va,/' arch/arm64/include/asm/kvm_mmu.h
sed -i 's/pud_ERROR(\*pud);/pr_err("KVM: invalid PUD %llx\\n", (unsigned long long)pud_val(*pud));/' port/local_helpers.c
{ head -23 arch/arm64/kernel/entry-fpsimd.S; echo '.pushsection .hyp.text, "ax"'; sed -n '45,49p' arch/arm64/kernel/entry-fpsimd.S; echo '#endif'; echo '.popsection'; } >port/sve_local.S
echo 'kvm-y += sve_local.o' >>port/Makefile
