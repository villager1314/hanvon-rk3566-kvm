from pathlib import Path
import re
def edit(name,changes):
 p=Path('port')/name
 s=p.read_text()
 for a,b,c in changes:
  i=s.index(a)
  j=s.index(b,i+len(a)) if b else i+len(a)
  s=s[:i]+c+s[j:]
 p.write_text(s)
cpu=Path('arch/arm64/kernel/cpufeature.c').read_text()
regs=re.findall(r'^\s*ID_SANITISED\((\w+)\),',Path('port/a/sys_regs.c').read_text(),re.M)
assert len(regs)==26,len(regs)
tables=dict(re.findall(r'ARM64_FTR_REG\(SYS_(\w+), (\w+)\)',cpu))
src=cpu[:cpu.index('#define pr_fmt')]+'''
#include <linux/cpu.h>
#include <linux/mm.h>
#include <asm/cpufeature.h>
#include <asm/sysreg.h>
#include <asm/processor.h>
#include <asm/mmu_context.h>
#include "rk_ftr.h"
'''
src+=cpu[cpu.index('#define __ARM64_FTR_BITS'):cpu.index('/* meta feature')]
for table in sorted({tables[r] for r in regs}):
 i=cpu.index('static const struct arm64_ftr_bits '+table+'[]')
 src+=cpu[i:cpu.index('\n};',i)+3]+'\n'
src+='''struct rk_id { u32 id; const struct arm64_ftr_bits *bits; u64 value; };
static struct rk_id ids[] = {
'''
for r in regs: src+='	{ SYS_'+r+', '+tables[r]+' },\n'
src+='''};

static u64 rk_raw(u32 id)
{
	switch (id) {
'''
for r in regs: src+='	case SYS_'+r+': return read_sysreg_s(SYS_'+r+');\n'
src+='''	default: BUG();
	}
}

/* Same valid-field mask as init_cpu_ftr_reg. Reject heterogeneity instead
 * of exposing a feature that another physical CPU cannot provide. */
bool rk_ftr_match(bool first)
{
	unsigned int i;

	if (!system_supports_32bit_el0())
		return false;
	for (i = 0; i < ARRAY_SIZE(ids); i++) {
		const struct arm64_ftr_bits *b;
		u64 mask = 0, val;

		for (b = ids[i].bits; b->width; b++)
			mask |= arm64_ftr_mask(b);
		val = rk_raw(ids[i].id) & mask;
		if (first)
			ids[i].value = val;
		else if (ids[i].value != val)
			return false;
	}
	return true;
}

u64 rk_read_ftr(u32 id)
{
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(ids); i++)
		if (ids[i].id == id)
			return ids[i].value;
	WARN_ON_ONCE(1);
	return 0;
}
'''
Path('port/rk_ftr.c').write_text(src)
Path('port/rk_ftr.h').write_text('bool rk_ftr_match(bool first);\n')
with open('port/Makefile','a') as f:
 f.write('\nkvm-y += rk_ftr.o\nccflags-y += -Dread_sanitised_ftr_reg=rk_read_ftr\n')
edit('v/arm/arm.c',[
('static bool rk_vhe_cpu_ok(void)',None,'#include "rk_ftr.h"\nstatic bool rk_vhe_cpu_ok(void)'),
('if (WARN_ON_ONCE(!rk_vhe_cpu_ok()))',None,'if (WARN_ON_ONCE(!rk_vhe_cpu_ok() || !rk_ftr_match(false)))'),
('if (!rk_vhe_cpu_ok())\n		return -ENODEV;',None,'if (!rk_vhe_cpu_ok() || !rk_ftr_match(false))\n		return -ENODEV;'),
('if (!rk_vhe_cpu_ok()) {',None,'if (!rk_vhe_cpu_ok() || !rk_ftr_match(false)) {'),
('static void check_kvm_target_cpu(', 'struct kvm_vcpu *kvm_mpidr_to_vcpu', '''struct rk_probe { bool first; int result; };
static void check_kvm_target_cpu(void *data)
{
	struct rk_probe *p = data;
	p->result = rk_vhe_cpu_ok() && rk_ftr_match(p->first) ?
		kvm_target_cpu() : -ENODEV;
}

static int rk_check_cpus(void)
{
	struct rk_probe p = { .first = true };
	int cpu, err = -ENODEV;

	cpus_read_lock();
	if (num_online_cpus() != 4 || !cpumask_equal(cpu_online_mask, cpu_possible_mask))
		goto done;
	for_each_online_cpu(cpu) {
		err = smp_call_function_single(cpu, check_kvm_target_cpu, &p, 1);
		if (err)
			break;
		if (p.result < 0) {
			err = p.result;
			break;
		}
		p.first = false;
	}
done:
	cpus_read_unlock();
	return err;
}

'''),
('	int ret, cpu;\n	\n\n	if (!is_kernel_in_hyp_mode()',None,'\n	if (!is_kernel_in_hyp_mode()'),
('	for_each_online_cpu(cpu) {\n		err = smp_call_function_single(cpu, check_kvm_target_cpu, &ret', '	err = init_common_resources();','''	err = rk_check_cpus();
	if (err)
		return err;

''')])
