from pathlib import Path

def edit(name, changes):
    p = Path('port') / name
    s = p.read_text()
    for start, end, replacement in changes:
        assert s.count(start) == 1, start
        i = s.index(start)
        j = s.index(end, i+len(start)) if end else i+len(start)
        s = s[:i]+replacement+s[j:]
    p.write_text(s)

# Match the SSB-safe list and hardware SSBS path in this kernel only.
errata = Path('arch/arm64/kernel/cpu_errata.c').read_text()
assert 'MIDR_ALL_VERSIONS(MIDR_CORTEX_A55)' in errata.split('arm64_ssb_cpus[] = {')[1].split('};')[0]
gate = """/* Called on the target CPU with migration disabled. No firmware WA2
 * emulation: admit only the observed A55 revision with hardware SSBS.
 */
static bool rk_vhe_cpu_ok(void)
{
	unsigned int ssbs;

	if (!is_kernel_in_hyp_mode() || !has_vhe() ||
	    read_cpuid_id() != 0x412fd050U ||
	    !cpus_have_const_cap(ARM64_SSBS) ||
	    cpus_have_const_cap(ARM64_SSBD))
		return false;
	ssbs = cpuid_feature_extract_unsigned_field(
		read_sysreg_s(SYS_ID_AA64PFR1_EL1), ID_AA64PFR1_SSBS_SHIFT);
	return ssbs == ID_AA64PFR1_SSBS_PSTATE_ONLY ||
	       ssbs == ID_AA64PFR1_SSBS_PSTATE_INSNS;
}

"""
edit('v/arm/arm.c', [
('void kvm_arch_vcpu_load(',None,gate+'void kvm_arch_vcpu_load('),
('WARN_ON_ONCE(!is_kernel_in_hyp_mode() || !has_vhe())',None,'WARN_ON_ONCE(!rk_vhe_cpu_ok() || !__this_cpu_read(kvm_arm_hardware_enabled))'),
('is_kernel_in_hyp_mode() && has_vhe() ? kvm_target_cpu()',None,'rk_vhe_cpu_ok() ? kvm_target_cpu()'),
('if (!is_kernel_in_hyp_mode() || !has_vhe())\n\t\treturn -ENODEV;',None,'if (!rk_vhe_cpu_ok())\n\t\treturn -ENODEV;'),
('if (!__this_cpu_read(kvm_arm_hardware_enabled)) {',None,'''if (WARN_ON_ONCE(!rk_vhe_cpu_ok()))
		return;
	if (!__this_cpu_read(kvm_arm_hardware_enabled)) {'''),
('if (__this_cpu_read(kvm_arm_hardware_enabled))\n\t\t\t/* The hardware',None,'''if (!rk_vhe_cpu_ok()) {
			__this_cpu_write(kvm_arm_hardware_enabled, 0);
			return NOTIFY_OK;
		}
		if (__this_cpu_read(kvm_arm_hardware_enabled))
			/* The hardware''')])
edit('a/hyp/hyp-entry.S',[('	/* ARM_SMCCC_ARCH_WORKAROUND_2 handling */','wa_epilogue:', '	b	el1_trap\n\n')])
edit('a/hyp/switch.c',[('static inline bool __hyp_text __needs_ssbd_off','/* Switch to the guest for VHE','')])
p = Path('port/a/hyp/switch.c')
s = p.read_text()
for who in ['guest','host']:
    call = '\t__set_'+who+'_arch_workaround_state(vcpu);\n'
    assert s.count(call)==2
    s=s.replace(call,'')
p.write_text(s)
edit('a/reset.c',[('	/* Default workaround setup','	/* Reset timer */','')])
edit('v/arm/psci.c',[('		case ARM_SMCCC_ARCH_WORKAROUND_2:', '\n		}\n		break;\n	default:', '''		case ARM_SMCCC_ARCH_WORKAROUND_2:
			/* rk_vhe_cpu_ok restricts this to SSB-safe A55 CPUs. */
			val = SMCCC_RET_NOT_REQUIRED;
			break;''')])
# CPU PM registration is fallible. Keep callbacks out of freed module text.
edit('v/arm/arm.c', [
('static void __init hyp_cpu_pm_init(void)', 'static int init_common_resources', '''#endif

static bool rk_pm_registered;

static int hyp_cpu_pm_init(void)
{
#ifdef CONFIG_CPU_PM
	int err = cpu_pm_register_notifier(&hyp_init_cpu_pm_nb);

	if (err)
		return err;
	rk_pm_registered = true;
#endif
	return 0;
}

static void hyp_cpu_pm_exit(void)
{
#ifdef CONFIG_CPU_PM
	if (rk_pm_registered) {
		cpu_pm_unregister_notifier(&hyp_init_cpu_pm_nb);
		rk_pm_registered = false;
	}
#endif
}

'''),
('	hyp_cpu_pm_init();',None,'''	err = hyp_cpu_pm_init();
	if (err)
		goto out;'''),
('/* NOP: Compiling as a module not supported */', '	kvm_perf_teardown();','''void kvm_arch_exit(void)
{
	hyp_cpu_pm_exit();
''')])
