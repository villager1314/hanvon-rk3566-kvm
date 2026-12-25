from pathlib import Path
assert 'CONFIG_KERNEL_MODE_NEON=y' in Path('out/.config').read_text().splitlines()
p=Path('port/a/fpsimd.c')
s=p.read_text()
s=s[:s.index('/*\n * Prepare vcpu for saving')]
s=s.replace('before kvm_arch_vcpu_load_fp(vcpu)', 'before the guest entry loop')
p.write_text(s)
p=Path('port/a/hyp/switch.c')
s=p.read_text()
a='''	if (vcpu->arch.flags & KVM_ARM64_FP_ENABLED)
		__fpsimd_save_fpexc32(vcpu);'''
assert s.count(a)==2
s=s.replace(a,'''	/* Write back before the host may use SIMD or migrate the thread. */
	if (vcpu->arch.flags & KVM_ARM64_FP_ENABLED) {
		__fpsimd_save_fpexc32(vcpu);
		__fpsimd_save_state(&vcpu->arch.ctxt.gp_regs.fp_regs);
		vcpu->arch.flags &= ~KVM_ARM64_FP_ENABLED;
	}''')
p.write_text(s)
p=Path('port/v/arm/arm.c')
s=p.read_text()
i=s.index('#include ')
s=s[:i]+'#include <asm/neon.h>\n#include <asm/simd.h>\n'+s[i:]
for x in ['\tkvm_arch_vcpu_load_fp(vcpu);','\tkvm_arch_vcpu_put_fp(vcpu);','\t\tkvm_arch_vcpu_ctxsync_fp(vcpu);']:
 assert s.count(x)==1
 s=s.replace(x+'\n','')
s=s.replace('if (!kvm_arch_check_sve_has_vhe()) {','''/* Only the non-SVE FPSIMD context is supported by this port. */
	if (!system_supports_fpsimd() || system_supports_sve())
		return -EOPNOTSUPP;

	if (!kvm_arch_check_sve_has_vhe()) {''')
s=s.replace('		kvm_pmu_flush_hwstate(vcpu);','''		if (!may_use_simd()) {
			preempt_enable();
			ret = -EBUSY;
			break;
		}
		kernel_neon_begin();
		vcpu->arch.flags &= ~(KVM_ARM64_FP_ENABLED | KVM_ARM64_FP_HOST |
				       KVM_ARM64_HOST_SVE_IN_USE | KVM_ARM64_HOST_SVE_ENABLED);
		kvm_pmu_flush_hwstate(vcpu);''')
s=s.replace('			local_irq_enable();\n			preempt_enable();\n			continue;', '''			kernel_neon_end();
			local_irq_enable();
			preempt_enable();
			continue;''')
s=s.replace('		vcpu->stat.exits++;','		kernel_neon_end();\n		vcpu->stat.exits++;')
assert s.count('kernel_neon_end();')==2 and s.count('kernel_neon_begin();')==1
p.write_text(s)
