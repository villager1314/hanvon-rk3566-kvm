from pathlib import Path
def edit(path,src,dst):
 p=Path(path);s=p.read_text();assert s.count(src)==1,(path,src);p.write_text(s.replace(src,dst))
cfg=set(Path('out/.config').read_text().splitlines())
assert {'CONFIG_ARM64_VA_BITS=39','CONFIG_ARM64_4K_PAGES=y','CONFIG_PGTABLE_LEVELS=3'}<=cfg
assert 'CONFIG_ACPI_APEI_SEA=y' not in cfg
mm='port/v/arm/mmu.c'
h='arch/arm64/include/asm/kvm_mmu.h'
edit(mm,'if (!handle_guest_sea(fault_ipa, kvm_vcpu_get_hsr(vcpu)))\n\t\t\treturn 1;', '''#ifdef CONFIG_ACPI_APEI_SEA
		if (!handle_guest_sea(fault_ipa, kvm_vcpu_get_hsr(vcpu)))
			return 1;
#endif''')
edit(mm,'hyp_idmap_start = ALIGN_DOWN(hyp_idmap_start, PAGE_SIZE);','''/* Only support the 39-bit non-extended ID map on this target. */
	if (hyp_idmap_start >= BIT_ULL(VA_BITS) ||
	    __pa((unsigned long)high_memory - 1) >= BIT_ULL(VA_BITS))
		return -ERANGE;
	hyp_idmap_start = ALIGN_DOWN(hyp_idmap_start, PAGE_SIZE);''')
edit(h,'return __cpu_uses_extended_idmap_level();','''/* kvm_mmu_init rejects a physical range requiring more levels. */
	return ARM64_HW_PGTABLE_LEVELS(VA_BITS) > CONFIG_PGTABLE_LEVELS;''')
edit(h,'return idmap_ptrs_per_pgd;', 'return PTRS_PER_PGD;')
edit('port/a/hyp-init.S','ldr_l\tx5, idmap_t0sz','mov\tx5, #(64 - VA_BITS)')
s=Path(h).read_text()
a=s.index('if (icache_is_aliasing()) {',s.index('static inline void __invalidate_icache_guest_page'))
b=s.index('\n}',a)
edit(h,s[a:b],'''/* Without the host cache policy, cover all aliases conservatively. */
	__flush_icache_all();''')
edit('port/a/hyp/tlb.c','if (!has_vhe() && icache_is_vpipt())','if (!has_vhe())')
