set -eu
grep -qx CONFIG_ARM64_4K_PAGES=y out/.config
sed -n '1,38p;239,432p;574,606p;638,701p;847,907p;963,1017p;1479,$p' arch/arm64/kernel/insn.c >port/insn_local.c
cp hyp.lds port/
echo 'kvm-y += insn_local.o
LDFLAGS_kvm.o += -T $(src)/hyp.lds' >>port/Makefile
sed -i 's/__pa_symbol(__hyp_idmap_text_start)/page_to_phys(vmalloc_to_page(__hyp_idmap_text_start))/' port/a/va_layout.c
sed -i 's/kvm_virt_to_phys(__hyp_idmap_text_start)/page_to_phys(vmalloc_to_page(__hyp_idmap_text_start))/;s/kvm_virt_to_phys(__hyp_idmap_text_end)/hyp_idmap_start + ((unsigned long)__hyp_idmap_text_end - (unsigned long)__hyp_idmap_text_start)/;s/kvm_virt_to_phys(__kvm_hyp_init)/hyp_idmap_start + ((unsigned long)__kvm_hyp_init - (unsigned long)__hyp_idmap_text_start)/' port/v/arm/mmu.c
