/* SPDX-License-Identifier: GPL-2.0 */
#include "rk_ram.h"
/* Global hard ceiling in addition to requiring a privileged VM owner. */
#define RK_LIMIT ((2UL << 30) >> PAGE_SHIFT)
static atomic_long_t rk_pages = ATOMIC_LONG_INIT(0);

static void rk_release(struct kref *ref)
{
	struct rk_ram *r = container_of(ref, struct rk_ram, refs);
	unsigned long i;

	if (r->pages)
		for (i = 0; i < r->count && r->pages[i]; i++) {
			put_page(r->pages[i]);
			cond_resched();
		}
	kvfree(r->pages);
	atomic_long_sub(r->count, &rk_pages);
	kfree(r);
}

void rk_put(struct rk_ram *r)
{
	if (r)
		kref_put(&r->refs, rk_release);
}

static void rk_open(struct vm_area_struct *v)
{
	struct rk_ram *r = v->vm_private_data;

	kref_get(&r->refs);
}

static void rk_close(struct vm_area_struct *v)
{
	struct rk_ram *r = v->vm_private_data;
	struct kvm *k = r->owner;

	/* vm_file pins the VM. Revoke the entire object even on an
	 * unexpected VMA clone. No new S2 PTE may survive this point. */
	spin_lock_irq(&k->mmu_lock);
	spin_lock(&r->access);
	WRITE_ONCE(r->revoked, true);
	spin_unlock(&r->access);
	spin_unlock_irq(&k->mmu_lock);
	kvm_mmu_notifier_invalidate_range_start(&k->mmu_notifier, k->mm,
						r->start, r->end, true);
	kvm_mmu_notifier_invalidate_range_end(&k->mmu_notifier, k->mm,
					      r->start, r->end);
	rk_put(r);
}

static vm_fault_t rk_fault(struct vm_fault *vmf)
{
	struct rk_ram *r = vmf->vma->vm_private_data;

	if (vmf->vma->vm_mm != r->owner->mm || READ_ONCE(r->revoked) ||
	    vmf->pgoff >= r->count || PageHWPoison(r->pages[vmf->pgoff]))
		return VM_FAULT_SIGBUS;
	vmf->page = r->pages[vmf->pgoff];
	get_page(vmf->page);
	return 0;
}

static int rk_split(struct vm_area_struct *v, unsigned long addr)
{
	return -EINVAL;
}

static int rk_move(struct vm_area_struct *v)
{
	return -EINVAL;
}

static const struct vm_operations_struct rk_ops = {
	.open = rk_open, .close = rk_close, .fault = rk_fault,
	.split = rk_split, .mremap = rk_move,
};

static int rk_mmap(struct file *file, struct vm_area_struct *v)
{
	struct kvm *k = file->private_data;
	unsigned long n = vma_pages(v), i;
	struct rk_ram *r;
	int err = -ENOMEM;

	if (k->mm != current->mm || v->vm_mm != k->mm ||
	    !capable(CAP_SYS_RESOURCE))
		return -EPERM;
	if (!n || n > RK_LIMIT || v->vm_pgoff || !(v->vm_flags & VM_SHARED) ||
	    !(v->vm_flags & VM_WRITE) || !(v->vm_flags & VM_READ) ||
	    (v->vm_flags & VM_EXEC))
		return -EINVAL;
	r = kzalloc(sizeof(*r), GFP_KERNEL);
	if (!r)
		return -ENOMEM;
	kref_init(&r->refs);
	spin_lock_init(&r->access);
	r->owner = k;
	r->start = v->vm_start;
	r->end = v->vm_end;
	r->count = n;
	if (atomic_long_add_return(n, &rk_pages) > RK_LIMIT)
		goto fail;
	r->pages = kvcalloc(n, sizeof(*r->pages), GFP_KERNEL);
	if (!r->pages)
		goto fail;
	for (i = 0; i < n; i++) {
		if (fatal_signal_pending(current)) {
			err = -EINTR;
			goto fail;
		}
		r->pages[i] = alloc_page(GFP_HIGHUSER | __GFP_ZERO |
					 __GFP_NORETRY | __GFP_NOWARN);
		if (!r->pages[i])
			goto fail;
		cond_resched();
	}
	v->vm_flags &= ~VM_MAYEXEC;
	v->vm_flags |= VM_DONTCOPY | VM_DONTDUMP | VM_DONTEXPAND | VM_IO;
	v->vm_private_data = r;
	v->vm_ops = &rk_ops;
	return 0;
fail:
	rk_put(r);
	return err;
}

/* Caller holds mmap_sem. A live slot owns an independent reference until
 * KVM has retired the old memslot array under SRCU and unmapped Stage-2. */
int rk_bind(struct kvm *k, struct kvm_memory_slot *slot)
{
	unsigned long a = slot->userspace_addr;
	struct vm_area_struct *v = find_vma(k->mm, a);
	struct rk_ram *r;

	if (!v || v->vm_ops != &rk_ops || a < v->vm_start ||
	    !(v->vm_flags & VM_READ) || !(v->vm_flags & VM_WRITE) ||
	    slot->npages > ((v->vm_end - a) >> PAGE_SHIFT))
		return -EINVAL;
	r = v->vm_private_data;
	if (r->owner != k || r->start != v->vm_start || r->end != v->vm_end ||
	    v->vm_pgoff || READ_ONCE(r->revoked) ||
	    (slot->rk_ram && slot->rk_ram != r))
		return -EFAULT;
	if (!slot->rk_ram) {
		kref_get(&r->refs);
		slot->rk_ram = r;
	}
	return 0;
}
