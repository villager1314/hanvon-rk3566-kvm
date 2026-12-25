/* SPDX-License-Identifier: GPL-2.0 */
#include <linux/kref.h>
struct rk_ram {
	struct kref refs;
	spinlock_t access;
	struct kvm *owner;
	unsigned long start, end, count;
	struct page **pages;
	bool revoked;
};
int rk_bind(struct kvm *, struct kvm_memory_slot *);
void rk_put(struct rk_ram *);

/* Called with a live memslot snapshot. HVA is only an immutable offset. */
static inline struct page *rk_slot_page(struct kvm_memory_slot *s, gfn_t gfn)
{
	struct rk_ram *r;
	unsigned long base, offset;

	if (!s || (s->flags & KVM_MEMSLOT_INVALID) ||
	    gfn < s->base_gfn || gfn - s->base_gfn >= s->npages)
		return NULL;
	r = s->rk_ram;
	if (!r || READ_ONCE(r->revoked) || s->userspace_addr < r->start)
		return NULL;
	base = (s->userspace_addr - r->start) >> PAGE_SHIFT;
	offset = gfn - s->base_gfn;
	if (base >= r->count || offset >= r->count - base ||
	    PageHWPoison(r->pages[base + offset]))
		return NULL;
	return r->pages[base + offset];
}
