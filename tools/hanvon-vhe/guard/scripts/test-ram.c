/* Run with cc -Wall -Werror -fsanitize=address,undefined test-ram.c -o test-ram */
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdlib.h>
#include <errno.h>
#include <stdio.h>
#define PAGE_SHIFT 12
#define VM_READ 1
#define VM_WRITE 2
#define VM_EXEC 4
#define VM_MAYEXEC 8
#define VM_SHARED 16
#define VM_IO 32
#define VM_DONTCOPY 64
#define VM_DONTDUMP 128
#define VM_DONTEXPAND 256
#define VM_FAULT_SIGBUS 2
#define vma_pages(v) (((v)->vm_end-(v)->vm_start)>>PAGE_SHIFT)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define capable(x) permitted
#define cond_resched() ((void)0)
#define spin_lock(x) ((void)0)
#define spin_unlock(x) ((void)0)
#define fatal_signal_pending(x) (live==interrupt_at)
#define kzalloc(n,f) calloc(1,n)
#define kfree free
#define kvfree free
#define kvcalloc(n,s,f) (fail_array ? NULL : calloc(n,s))
#define atomic_long_add_return(n,p) (*(p)+=(n))
#define atomic_long_sub(n,p) (*(p)-=(n))
#define ATOMIC_LONG_INIT(v) (v)
#define PageHWPoison(p) ((p)->poison)
typedef long atomic_long_t;
typedef int vm_fault_t;
struct kvm {void *mm; int mmu_notifier;};
struct kvm_memory_slot {unsigned long userspace_addr,npages; struct rk_ram *rk_ram;};
struct file {struct kvm *private_data;};
struct page {int refs,poison;};
struct kref {int n;};
struct vm_area_struct {unsigned long vm_start,vm_end,vm_flags,vm_pgoff;
 void *vm_private_data,*vm_mm; const struct vm_operations_struct *vm_ops;};
struct vm_fault {struct vm_area_struct *vma; unsigned long pgoff; struct page *page;};
struct vm_operations_struct {
 void (*open)(struct vm_area_struct*),(*close)(struct vm_area_struct*);
 int (*fault)(struct vm_fault*),(*split)(struct vm_area_struct*,unsigned long),(*mremap)(struct vm_area_struct*);
};
static int permitted=1,live,fail_at=-1,interrupt_at=-1,fail_array,invalidations;
static struct kvm vm,other,*current=&vm;
static struct vm_area_struct v;
static struct vm_area_struct *find_vma(void *mm,unsigned long a){return &v;}
static void kref_init(struct kref *k){k->n=1;}
static void kref_get(struct kref *k){assert(k->n>0); k->n++;}
static void kref_put(struct kref *k,void(*fn)(struct kref*)){assert(k->n>0);if(!--k->n)fn(k);}
static struct page *page_alloc(void){
 if(live==fail_at)return NULL;
 struct page *p=calloc(1,sizeof(*p)); p->refs=1;live++;return p;
}
#define alloc_page(x) page_alloc()
static void get_page(struct page *p){p->refs++;}
static void put_page(struct page *p){if(!--p->refs){live--; free(p);}}
static void kvm_mmu_notifier_invalidate_range_start(int *m,void *mm,unsigned long a,unsigned long b,bool block){
 assert(m==&vm.mmu_notifier && mm==vm.mm && a==v.vm_start && b==v.vm_end && block && live==4);
 assert(!(invalidations++%2));
}
static void kvm_mmu_notifier_invalidate_range_end(int *m,void *mm,unsigned long a,unsigned long b){
 assert(invalidations++%2);
}
#include "rk_ram.inc"
int main(void){
 struct file f={&vm};
 struct kvm_memory_slot slot={0x2000,3,NULL};
 struct vm_fault fault={&v,3,NULL};
 vm.mm=other.mm=&vm;
 v=(struct vm_area_struct){0x1000,0x5000,VM_SHARED|VM_READ|VM_WRITE|VM_MAYEXEC,0,NULL,vm.mm,NULL};
 permitted=0; assert(rk_mmap(&f,&v)==-EPERM);permitted=1;
 v.vm_flags|=VM_EXEC;assert(rk_mmap(&f,&v)==-EINVAL);v.vm_flags&=~VM_EXEC;
 v.vm_pgoff=1;assert(rk_mmap(&f,&v)==-EINVAL);v.vm_pgoff=0;
 rk_pages=RK_LIMIT-1;assert(rk_mmap(&f,&v)==-ENOMEM && rk_pages==RK_LIMIT-1);rk_pages=0;
 fail_array=1;assert(rk_mmap(&f,&v)==-ENOMEM && !rk_pages);fail_array=0;
 for(fail_at=0;fail_at<4;fail_at++)assert(rk_mmap(&f,&v)==-ENOMEM && !live && !rk_pages);
 fail_at=-1;interrupt_at=2;assert(rk_mmap(&f,&v)==-EINTR && !live && !rk_pages);interrupt_at=-1;
 assert(!rk_mmap(&f,&v) && live==4 && rk_pages==4 && !(v.vm_flags&VM_MAYEXEC));
 assert(v.vm_ops->split(&v,0x2000)<0 && v.vm_ops->mremap(&v)<0);
 assert(rk_bind(&other,&slot)<0);
 slot.npages=4;assert(rk_bind(&vm,&slot)<0);slot.npages=3;
 assert(!rk_bind(&vm,&slot) && !rk_bind(&vm,&slot) && slot.rk_ram->refs.n==2);
 assert(!rk_fault(&fault) && fault.page==slot.rk_ram->pages[3]);put_page(fault.page);
 fault.pgoff=4;assert(rk_fault(&fault)==VM_FAULT_SIGBUS);fault.pgoff=0;
 rk_close(&v);assert(invalidations==2 && live==4 && slot.rk_ram->revoked);
 assert(rk_fault(&fault)==VM_FAULT_SIGBUS && rk_bind(&vm,&slot)<0);
 rk_put(slot.rk_ram);assert(!live && !rk_pages);
 assert(!rk_mmap(&f,&v));rk_open(&v);rk_close(&v);assert(live==4);rk_close(&v);
 assert(!live && !rk_pages && invalidations==6);
 puts("PASS simulated VM RAM allocation, rollback, permission, bounds, owner, fault, revoke, refcounts");
}
