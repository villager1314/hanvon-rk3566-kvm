from pathlib import Path
def edit(f,a,b):
 p=Path('port')/f;s=p.read_text(); assert s.count(a)==1,(f,a,s.count(a));p.write_text(s.replace(a,b))
def span(f,a,b,t):
 s=(Path('port')/f).read_text();i=s.index(a);j=s.index(b,i);edit(f,s[i:j],t)
a='v/arm/arm.c'
edit(a,'static DEFINE_PER_CPU(unsigned long, kvm_arm_hyp_stack_page);','')
span(a,'static void cpu_init_hyp_mode(', '\tkvm_arm_init_debug();','''static void cpu_hyp_reinit(void)
{
	__cpu_init_stage2();
	kvm_timer_init_vhe();
''')
span(a,'case CPU_PM_ENTER:', 'case CPU_PM_ENTER_FAILED:', '''case CPU_PM_ENTER:
		/* No nVHE vectors are installed by this module. */
		return NOTIFY_OK;
	''')
edit(a,'		cpu_hyp_reset();\n','')
span(a,'static void teardown_hyp_mode(', 'static void check_kvm_target_cpu(', '')
edit(a,'*(int *)ret = kvm_target_cpu();','*(int *)ret = is_kernel_in_hyp_mode() && has_vhe() ? kvm_target_cpu() : -ENODEV;')
edit(a,'bool in_hyp_mode;','')
edit(a,'if (!is_hyp_mode_available()) {','if (!is_kernel_in_hyp_mode() || !has_vhe()) {')
edit(a,'smp_call_function_single(cpu, check_kvm_target_cpu, &ret, 1);','''err = smp_call_function_single(cpu, check_kvm_target_cpu, &ret, 1);
		if (err)
			return err;''')
edit(a,'int kvm_arch_hardware_enable(void)\n{','''int kvm_arch_hardware_enable(void)
{
	if (!is_kernel_in_hyp_mode() || !has_vhe())
		return -ENODEV;''')
span(a,'	in_hyp_mode = is_kernel_in_hyp_mode();','/* NOP: Compiling','''	err = init_subsystems();
	if (err)
		hyp_cpu_pm_exit();
	else
		kvm_info("VHE-only initialization complete\\n");
	return err;
}

''')
span(a,'		if (has_vhe()) {\n			kvm_arm_vhe_guest_enter();','		vcpu->mode = OUTSIDE_GUEST_MODE;', '''		kvm_arm_vhe_guest_enter();
		ret = kvm_vcpu_run_vhe(vcpu);
		kvm_arm_vhe_guest_exit();

''')
m='v/arm/mmu.c'
span(m,'phys_addr_t kvm_get_idmap_vector(void)','void kvm_arch_commit_memory_region(', '')
edit(m,'static unsigned long hyp_idmap_end;\nstatic phys_addr_t hyp_idmap_vector;','')
edit('Makefile','kvm-y += a/hyp-init.o\n','')
edit('hyp.lds','ASSERT(SIZEOF(.hyp.idmap.text) > 0 && SIZEOF(.hyp.idmap.text) <= 4096, "invalid HYP idmap")','ASSERT(SIZEOF(.hyp.idmap.text) == 0, "unexpected nVHE code")')
span('a/hyp/hyp-entry.S','	mrs	x1, vttbr_el2		// If vttbr is valid','el1_hvc_guest:', '''	/* VHE host calls EL2 directly. Never dispatch guest HVC as a host call. */
''')
s='a/hyp/switch.c'
edit(s,'static void deactivate_traps_vhe(void)','static void deactivate_traps_vhe(struct kvm_vcpu *vcpu)')
edit(s,'extern char vectors[];	/* kernel exception vectors */','u64 host_vbar = vcpu->arch.host_cpu_context->sys_regs[VBAR_EL1];')
edit(s,'write_sysreg(vectors, vbar_el1);','write_sysreg(host_vbar, vbar_el1);\n	isb();')
edit(s,'		deactivate_traps_vhe();','		deactivate_traps_vhe(vcpu);')
edit(s,'	sysreg_save_host_state_vhe(host_ctxt);','''	sysreg_save_host_state_vhe(host_ctxt);
	/* Host VBAR alias, distinct from guest VBAR_EL12. */
	host_ctxt->sys_regs[VBAR_EL1] = read_sysreg(vbar_el1);''')
# No ID map on VHE. Never derive a module address from an empty section.
span('hyp.lds','  .hyp.idmap.text : ALIGN','  .hyp.text : ALIGN','')
edit('hyp.lds','ASSERT(SIZEOF(.hyp.idmap.text) == 0, "unexpected nVHE code")','')
f='a/va_layout.c'
span(f,'static u8 tag_lsb;', 'void __init kvm_update_va_mask', '')
span(f,'	BUG_ON(nr_inst != 5);','void *__kvm_bp_vect_base;', '''	if (WARN_ON(nr_inst != 5 || !has_vhe()))
		return;
	/* VHE host and HYP use the same VA, as in the upstream VHE branch. */
	for (i = 0; i < nr_inst; ++i)
		updptr[i] = cpu_to_le32(aarch64_insn_gen_nop());
}

''')
p=Path('port/a/va_layout.c')
s=p.read_text()
p.write_text(s[:s.index('	u64 addr;',s.index('void kvm_patch_vector_branch'))]+'''	/* The original VHE branch retains the direct vector branch. */
	WARN_ON_ONCE(nr_inst != 5 || !has_vhe() ||
		     cpus_have_const_cap(ARM64_HARDEN_EL2_VECTORS));
}
''')
