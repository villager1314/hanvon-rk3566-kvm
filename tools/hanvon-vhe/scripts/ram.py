from pathlib import Path
for name in ['rk_ram.h','rk_ram.inc']:
 Path('port/'+name).write_bytes(Path(name).read_bytes())
p=Path('include/linux/kvm_host.h')
s=p.read_text()
assert 'struct rk_ram' not in s
p.write_text(s.replace('struct kvm_memory_slot {','struct kvm_memory_slot {\n#ifdef PORT_KVM\n	struct rk_ram *rk_ram;\n#endif'))
def edit(name,changes):
 p=Path('port')/name
 s=p.read_text()
 for a,b,c in changes:
  i=s.index(a)
  j=s.index(b,i+len(a)) if b else i+len(a)
  s=s[:i]+c+s[j:]
 p.write_text(s)
edit('v/kvm_main.c',[
('static void kvm_mmu_notifier_invalidate_range(', 'static int kvm_mmu_notifier_invalidate_range_start',''),
('static int kvm_mmu_notifier_clear_flush_young', 'static struct kvm_memslots *kvm_alloc_memslots','''#include "rk_ram.inc"
#else
#error Private RAM requires the KVM invalidation fields
#endif

'''),
('	r = kvm_init_mmu_notifier(kvm);','	r = kvm_arch_post_init_vm(kvm);',''),
('out_err:\n#if defined(PORT_KVM) && defined(KVM_ARCH_WANT_MMU_NOTIFIER)', 'out_err_no_mmu_notifier:', '''out_err:
	kvm_arch_flush_shadow_all(kvm);
'''),
('#if defined(PORT_KVM) && defined(KVM_ARCH_WANT_MMU_NOTIFIER)\n	mmu_notifier_unregister','	kvm_arch_destroy_vm(kvm);','	kvm_arch_flush_shadow_all(kvm);\n'),
('		new.dirty_bitmap = NULL;\n		memset(&new.arch',None,'		new.dirty_bitmap = NULL;\n		new.rk_ram = NULL;\n		memset(&new.arch'),
('static struct file_operations kvm_vm_fops = {',None,'static struct file_operations kvm_vm_fops = {\n	.mmap = rk_mmap,'),
('if (!slot || slot->flags & KVM_MEMSLOT_INVALID)\n		return KVM_HVA_ERR_BAD;',None,'''if (!slot || slot->flags & KVM_MEMSLOT_INVALID || !slot->rk_ram ||
	    READ_ONCE(slot->rk_ram->revoked))
		return KVM_HVA_ERR_BAD;''')])
edit('v/arm/mmu.c',[
('static bool transparent_hugepage_adjust','static bool kvm_is_write_fault',''),
('static void kvm_send_hwpoison_signal','static int user_mem_abort','#include "rk_ram.h"\n\n'),
('bool write_fault, exec_fault, writable, hugetlb = false, force_pte = false;',None,'''bool write_fault, exec_fault, writable;
	struct rk_ram *ram = memslot->rk_ram;
	unsigned long index;'''),
('	struct vm_area_struct *vma;\n	kvm_pfn_t pfn;',None,'	kvm_pfn_t pfn;'),
('	/* Let\'s check if we will get back a huge page','	/* We need minimum second','''	/* memslot SRCU pins ram. Never translate a recycled HVA via GUP. */
	if (!ram || ram->owner != kvm || hva < ram->start || hva >= ram->end ||
	    READ_ONCE(ram->revoked))
		return -EFAULT;
	index = (hva - ram->start) >> PAGE_SHIFT;
	if (index >= ram->count || PageHWPoison(ram->pages[index]))
		return -EFAULT;
	writable = !(memslot->flags & KVM_MEM_READONLY);
	if (write_fault && !writable)
		return -EFAULT;

'''),
('	mmu_seq = vcpu->kvm->mmu_notifier_seq;', '		flags |= KVM_S2_FLAG_LOGGING_ACTIVE;', '''	mmu_seq = READ_ONCE(kvm->mmu_notifier_seq);
	smp_rmb();
	pfn = page_to_pfn(ram->pages[index]);
	if (logging_active) {
'''),
('	if (mmu_notifier_retry(kvm, mmu_seq))','		pte_t new_pte = pfn_pte', '''	if (READ_ONCE(ram->revoked)) {
		ret = -EFAULT;
		goto out_unlock;
	}
	if (mmu_notifier_retry(kvm, mmu_seq))
		goto out_unlock;
	{
'''),
('	kvm_set_pfn_accessed(pfn);\n	kvm_release_pfn_clean(pfn);\n	return ret;',None,'	return ret;'),
('	hva_t hva = mem->userspace_addr;', 'int kvm_arch_create_memslot', '''	int ret;

	if (change == KVM_MR_DELETE)
		return 0;
	if (current->mm != kvm->mm || memslot->base_gfn + memslot->npages >
	    (KVM_PHYS_SIZE >> PAGE_SHIFT))
		return -EINVAL;
	down_read(&kvm->mm->mmap_sem);
	ret = rk_bind(kvm, memslot);
	if (!ret && change != KVM_MR_FLAGS_ONLY) {
		spin_lock(&kvm->mmu_lock);
		stage2_flush_memslot(kvm, memslot);
		spin_unlock(&kvm->mmu_lock);
	}
	up_read(&kvm->mm->mmap_sem);
	return ret;
}

void kvm_arch_free_memslot(struct kvm *kvm, struct kvm_memory_slot *free,
			   struct kvm_memory_slot *dont)
{
	if (!dont || free->rk_ram != dont->rk_ram)
		rk_put(free->rk_ram);
}

''')])
edit('v/arm/mmu.c',[('static int stage2_set_pmd_huge','static bool stage2_is_exec','')])
edit('v/kvm_main.c',[
('	r = hardware_enable_all();\n	if (r)\n		goto out_err_no_disable;',None,'''	r = hardware_enable_all();
	if (r)
		goto out_err_arch;'''),
('out_err:\n	kvm_arch_flush_shadow_all(kvm);\nout_err_no_mmu_notifier:',None,'out_err:\nout_err_no_mmu_notifier:'),
('out_err_no_srcu:\n	hardware_disable_all();\nout_err_no_disable:',None,'''out_err_no_srcu:
	hardware_disable_all();
out_err_arch:
	kvm_arch_flush_shadow_all(kvm);
	kvm_arch_destroy_vm(kvm);
out_err_no_disable:''')])
edit('v/arm/mmu.c',[
('	memslot = gfn_to_memslot(vcpu->kvm, gfn);\n	hva =',None,'''	memslot = gfn_to_memslot(vcpu->kvm, gfn);
	if (memslot && memslot->rk_ram && READ_ONCE(memslot->rk_ram->revoked)) {
		ret = -EFAULT;
		goto out_unlock;
	}
	hva ='''),
('			kvm_set_pfn_dirty(pfn);\n			mark_page_dirty(kvm, gfn);',None,'''			/* Kernel-owned RAM is never written back as a file. */
			mark_page_dirty(kvm, gfn);''')])
