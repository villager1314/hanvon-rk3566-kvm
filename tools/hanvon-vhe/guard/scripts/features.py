from pathlib import Path
assert all(x in Path('out/.config').read_text().splitlines() for x in ('CONFIG_ARM64_RAS_EXTN=y','CONFIG_ARM64_SSBD=y'))
p=Path('port/a/handle_exit.c')
s=p.read_text()
a=s.index('static void kvm_handle_guest_serror')
b=s.index('static int handle_hvc',a)
s=s[:a]+'''/* Local CPU feature test, matching this tree's cpufeature.c. */
static bool rk_cpu_ras(void)
{
	if (WARN_ON(preemptible()))
		return false;
	return cpuid_feature_extract_unsigned_field(
		read_sysreg_s(SYS_ID_AA64PFR0_EL1), ID_AA64PFR0_RAS_SHIFT)
		>= ID_AA64PFR0_RAS_V1;
}

/* Same classification as arch/arm64/kernel/traps.c, guest path only. */
static void kvm_handle_guest_serror(struct kvm_vcpu *vcpu, u32 esr)
{
	if ((esr & ESR_ELx_IDS) || !rk_cpu_ras()) {
		kvm_inject_vabt(vcpu);
		return;
	}
	if ((esr & ESR_ELx_FSC) == ESR_ELx_FSC_SERROR) {
		switch (esr & ESR_ELx_AET) {
		case ESR_ELx_AET_CE:
		case ESR_ELx_AET_UEO:
			return;
		case ESR_ELx_AET_UEU:
		case ESR_ELx_AET_UER:
			kvm_inject_vabt(vcpu);
			return;
		}
	}
	/* Preserve the native uncontainable SError policy. */
	pr_crit("KVM: uncontainable SError on CPU%d, ESR 0x%08x\\n",
		smp_processor_id(), esr);
	nmi_panic(NULL, "Asynchronous SError Interrupt");
	cpu_park_loop();
}

'''+s[b:]
p.write_text(s.replace('this_cpu_has_cap(ARM64_HAS_RAS_EXTN)','rk_cpu_ras()'))
p=Path('arch/arm64/include/asm/kvm_host.h')
s=p.read_text()
assert s.count('this_cpu_has_cap(ARM64_SSBS)')==1
p.write_text(s.replace('this_cpu_has_cap(ARM64_SSBS)', '''!WARN_ON(preemptible()) &&
	    cpuid_feature_extract_unsigned_field(
		    read_sysreg_s(SYS_ID_AA64PFR1_EL1), ID_AA64PFR1_SSBS_SHIFT)
		    >= ID_AA64PFR1_SSBS_PSTATE_ONLY'''))
