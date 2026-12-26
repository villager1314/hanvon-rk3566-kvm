/* SPDX-License-Identifier: GPL-2.0 */
#include "rk_ram.h"
#include <linux/shmem_fs.h>
/* Charge the full reservation before accepting it. No smaller pin cap. */
#define RK_OBJECT_LIMIT ((3838UL << 20) >> PAGE_SHIFT)
static unsigned long rk_budget_mib = 2048;
module_param_named(budget_mib, rk_budget_mib, ulong, 0400);
#define RK_LIMIT (((rk_budget_mib > 3966UL ? 3966UL : rk_budget_mib) << 20) >> PAGE_SHIFT)
static atomic_long_t rk_pages = ATOMIC_LONG_INIT(0);

static void rk_release(struct kref *ref)
{
	struct rk_ram *r = container_of(ref, struct rk_ram, refs);
	unsigned long i;

	if (r->pages)
		for (i = 0; i < r->count; i++) {
			if (r->pages[i])
				put_page(r->pages[i]);
			cond_resched();
		}
	if (r->backing)
		fput(r->backing);
	kvfree(r->pages);
	atomic_long_sub(r->count, &rk_pages);
	kfree(r);
}

/* Caller holds a VMA or memslot reference. Pages remain pinned until the
 * last owner is gone. Never sleep while holding access or mmu_lock. */
struct page *rk_resolve(struct rk_ram *r, unsigned long index, bool sleepable)
{
	struct page *page, *candidate;
	unsigned long flags;

	if (index >= r->count || READ_ONCE(r->revoked))
		return NULL;
	page = smp_load_acquire(&r->pages[index]);
	if (page)
		return PageHWPoison(page) ? NULL : page;
	if (r->backing) {
		/* Non-sleeping software readers may only use resident pages. */
		if (!sleepable)
			return NULL;
		candidate = shmem_read_mapping_page_gfp(r->backing->f_mapping,
				index, GFP_HIGHUSER | __GFP_NORETRY |
				__GFP_NOWARN);
		if (IS_ERR(candidate))
			return NULL;
		/* Guest stores bypass shmem's normal page_mkwrite path. */
		if (!PageHWPoison(candidate))
			set_page_dirty_lock(candidate);
	} else {
		candidate = alloc_page((sleepable ? GFP_HIGHUSER : GFP_NOWAIT) |
				       __GFP_ZERO | __GFP_NORETRY | __GFP_NOWARN);
		if (!candidate)
			return NULL;
	}
	spin_lock_irqsave(&r->access, flags);
	page = NULL;
	if (!r->revoked) {
		page = r->pages[index];
		if (!page && !PageHWPoison(candidate)) {
			page = candidate;
			smp_store_release(&r->pages[index], page);
			candidate = NULL;
		}
	}
	spin_unlock_irqrestore(&r->access, flags);
	if (candidate)
		put_page(candidate);
	return page && !PageHWPoison(page) ? page : NULL;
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

	if (vmf->vma->vm_mm != r->owner->mm)
		return VM_FAULT_SIGBUS;
	vmf->page = rk_resolve(r, vmf->pgoff, true);
	if (!vmf->page)
		return VM_FAULT_SIGBUS;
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

static struct rk_ram *rk_create(struct kvm *k, unsigned long start,
				unsigned long n)
{
	struct rk_ram *r;

	if (!n || n > RK_OBJECT_LIMIT)
		return NULL;
	r = kzalloc(sizeof(*r), GFP_KERNEL);
	if (!r)
		return NULL;
	kref_init(&r->refs);
	spin_lock_init(&r->access);
	r->owner = k;
	r->start = start;
	r->end = start + (n << PAGE_SHIFT);
	r->count = n;
	if (atomic_long_add_return(n, &rk_pages) > RK_LIMIT)
		goto fail;
	r->pages = kvcalloc(n, sizeof(*r->pages), GFP_KERNEL);
	if (!r->pages)
		goto fail;
	return r;
fail:
	rk_put(r);
	return NULL;
}

static int rk_mmap(struct file *file, struct vm_area_struct *v)
{
	struct kvm *k = file->private_data;
	unsigned long n = vma_pages(v);
	struct rk_ram *r;

	if (k->mm != current->mm || v->vm_mm != k->mm ||
	    !capable(CAP_SYS_RESOURCE))
		return -EPERM;
	if (!n || n > RK_OBJECT_LIMIT || v->vm_pgoff || !(v->vm_flags & VM_SHARED) ||
	    !(v->vm_flags & VM_WRITE) || !(v->vm_flags & VM_READ) ||
	    (v->vm_flags & VM_EXEC))
		return -EINVAL;
	r = rk_create(k, v->vm_start, n);
	if (!r)
		return -ENOMEM;
	v->vm_flags &= ~VM_MAYEXEC;
	v->vm_flags |= VM_DONTCOPY | VM_DONTDUMP | VM_DONTEXPAND | VM_IO;
	v->vm_private_data = r;
	v->vm_ops = &rk_ops;
	return 0;
}

/* Opt-in file-object contract. No claim of generic HVA invalidation.
 * The application must delete the slot before unmapping its VMA. */
static bool rk_memfd;
module_param_named(sealed_memfd, rk_memfd, bool, 0400);

static int rk_bind_file(struct kvm *k, struct kvm_memory_slot *s,
			struct vm_area_struct *v)
{
	struct file *f = v->vm_file, *ref;
	struct inode *inode;
	struct rk_ram *r = s->rk_ram;
	const unsigned int required = F_SEAL_SEAL | F_SEAL_SHRINK |
					F_SEAL_GROW | F_SEAL_FUTURE_WRITE;
	unsigned int seals;
	bool valid;

	if (!rk_memfd || !capable(CAP_SYS_RESOURCE))
		return -EOPNOTSUPP;
	if (!f || !f->f_mapping || !(f->f_mode & FMODE_WRITE) ||
	    v->vm_mm != k->mm || v->vm_start != s->userspace_addr ||
	    v->vm_pgoff || vma_pages(v) != s->npages ||
	    (v->vm_flags & (VM_READ | VM_WRITE | VM_SHARED | VM_EXEC |
			    VM_IO | VM_PFNMAP)) != (VM_READ | VM_WRITE | VM_SHARED))
		return -EINVAL;
	/* shmem_mapping() isn't exported on #57. Never call the shmem
	 * helper on an unverified mapping (its implementation BUG_ONs). */
	ref = shmem_file_setup("rk-check", 0, 0);
	if (IS_ERR(ref))
		return PTR_ERR(ref);
	valid = f->f_op == ref->f_op &&
		f->f_mapping->a_ops == ref->f_mapping->a_ops;
	fput(ref);
	if (!valid)
		return -EINVAL;
	inode = file_inode(f);
	if (!inode || inode != f->f_mapping->host || !S_ISREG(inode->i_mode))
		return -EINVAL;
	/* shmem_zero_setup uses S_PRIVATE, also used by other kernel
	 * clients. Reject the entire class: MADV_REMOVE can punch holes
	 * after mmap_sem is dropped, even while we hold a page ref. */
	if (IS_PRIVATE(inode))
		return -EOPNOTSUPP;
	seals = READ_ONCE(SHMEM_I(inode)->seals);
	if ((seals & required) != required || (seals & F_SEAL_WRITE) ||
	    i_size_read(inode) != (loff_t)(v->vm_end - v->vm_start))
		return -EPERM;
	if (r)
		return r->owner == k && r->backing == f &&
			r->start == v->vm_start && r->end == v->vm_end &&
			r->count == s->npages && !READ_ONCE(r->revoked) ?
			0 : -EFAULT;
	r = rk_create(k, v->vm_start, s->npages);
	if (!r)
		return -ENOMEM;
	get_file(f);
	r->backing = f;
	s->rk_ram = r;
	return 0;
}

/* Caller holds mmap_sem. A live slot owns an independent reference until
 * KVM has retired the old memslot array under SRCU and unmapped Stage-2. */
int rk_bind(struct kvm *k, struct kvm_memory_slot *slot)
{
	unsigned long a = slot->userspace_addr;
	struct vm_area_struct *v = find_vma(k->mm, a);
	struct rk_ram *r;

	/* find_vma may return the next mapping across a hole. */
	if (!v || a < v->vm_start || a >= v->vm_end || !slot->npages ||
	    (a & (PAGE_SIZE - 1)) || v->vm_mm != k->mm ||
	    (v->vm_flags & VM_EXEC) ||
	    slot->npages > ((v->vm_end - a) >> PAGE_SHIFT))
		return -EINVAL;
	if (v->vm_ops != &rk_ops)
		return rk_bind_file(k, slot, v);
	if (!v->vm_private_data ||
	    !(v->vm_flags & VM_READ) || !(v->vm_flags & VM_WRITE))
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
