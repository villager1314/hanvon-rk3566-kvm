/* SPDX-License-Identifier: GPL-2.0 */
#include <linux/kref.h>
struct rk_ram {
	struct kref refs;
	struct kvm *owner;
	unsigned long start, end, count;
	struct page **pages;
	bool revoked;
};
int rk_bind(struct kvm *, struct kvm_memory_slot *);
void rk_put(struct rk_ram *);
