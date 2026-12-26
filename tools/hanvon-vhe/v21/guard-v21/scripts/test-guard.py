from pathlib import Path
import os, subprocess, tempfile
d=Path('port')
mmu=(d/'v/arm/mmu.c').read_text()
abort=mmu[mmu.index('static int user_mem_abort('):].split('\n}',1)[0]+'\n}\n'
src=Path('test-ram.c').read_text().replace('int mmu_notifier;', 'int mmu_notifier; unsigned long mmu_notifier_seq;').replace('struct rk_ram *rk_ram;', 'struct rk_ram *rk_ram; int flags;')
main=(d/'v/kvm_main.c').read_text()
copy=main[main.index('static int rk_copy('):].split('\n}',1)[0]+'\n}\n'
src=src.replace('#include "rk_ram.inc"', """#include <string.h>
typedef unsigned long gfn_t;
typedef int spinlock_t;
#define spin_lock_irq(x) ((void)0)
#define spin_unlock_irq(x) ((void)0)
#define spin_lock_init(x) ((void)0)
#define spin_lock_irqsave(x,f) ((f)=0)
#define spin_unlock_irqrestore(x,f) ((void)(f))
#define KVM_MEMSLOT_INVALID 2
#define PAGE_SIZE (1UL << PAGE_SHIFT)
#define page_address(p) ((p)->bytes)
#define memslot_is_readonly(s) ((s)->flags&1)
static unsigned int dirtied;
#define mark_page_dirty_in_slot(s,g) (dirtied++)
#include "port/rk_ram.inc"
"""+copy).replace('int refs,poison;', 'int refs,poison; unsigned char bytes[4096];').replace('int flags;};','int flags; unsigned long base_gfn;};')
src=src.replace('int main(void){' ,'''typedef unsigned long phys_addr_t, gfn_t, kvm_pfn_t, pgprot_t, pte_t;
struct kvm_mmu_memory_cache { int dummy; };
struct kvm_vcpu {struct kvm *kvm; struct {struct kvm_mmu_memory_cache mmu_page_cache;} arch;};
static int wr, ex, logging, topup, retry, writes, dirty, race;
static struct rk_ram *target;
static unsigned long last;
#define PAGE_S2 0
#define FSC_PERM 1
#define KVM_MEM_READONLY 1
#define KVM_S2_FLAG_LOGGING_ACTIVE 1
#define VM_BUG_ON(x) assert(!(x))
#define kvm_err(...) ((void)0)
#define kvm_is_write_fault(v) wr
#define kvm_vcpu_trap_is_exec_fault(v) ex
#define memslot_is_logging(m) logging
#define smp_rmb() ((void)0)
#define page_to_pfn(page) ((unsigned long)(page))
#define pfn_pte(p,t) ((p)|(t))
#define kvm_s2pte_mkwrite(p) ((p)|1UL)
#define kvm_s2pte_mkexec(p) ((p)|2UL)
#define mark_page_dirty(k,g) ((void)(g),dirty++)
#define clean_dcache_guest_page(p,s) ((void)0)
#define invalidate_icache_guest_page(p,s) ((void)0)
#define stage2_is_exec(k,i) false
#define mmu_notifier_retry(k,s) (retry || (k)->mmu_notifier_seq!=(s))
#define mmu_topup_memory_cache(m,a,b) ((void)(m),topup)
#define stage2_set_pte(k,m,i,p,f) ((void)(f),writes++,last=*(p),0)
#undef spin_lock
#define spin_lock(x) do { if(race) target->revoked=true; } while(0)
'''+abort+'''
static void test_s2(struct kvm_memory_slot *s){
 struct kvm_vcpu cpu={.kvm=&vm};
 target=s->rk_ram;
 unsigned char data=42;
 assert(!rk_copy(s,1,&data,4095,1,true) && dirtied==1);
 assert(target->pages[2]->bytes[4095]==42);
 data=0;assert(!rk_copy(s,1,&data,4095,1,false) && data==42);
 assert(rk_copy(s,1,&data,4095,2,true)<0);
 assert(rk_copy(s,3,&data,0,1,true)<0);
 s->flags=1;assert(rk_copy(s,1,&data,0,1,true)<0);
 s->flags=2;assert(rk_copy(s,1,&data,0,1,false)<0);
 s->flags=0;target->revoked=true;assert(rk_copy(s,1,&data,0,1,false)<0);
 target->revoked=false;assert(dirtied==1);
 puts("PASS shared software and S2 page lookup, revocation, RO, invalid, dirty and bounds");
 #define fault_at(x) user_mem_abort(&cpu,((unsigned long)(x)-0x2000),s,x,0)
 assert(fault_at(0x5000)==-EFAULT);
 assert(fault_at(0xfff)==-EFAULT);
 topup=-ENOMEM; assert(fault_at(0x2000)==-ENOMEM);topup=0;
 retry=1;assert(!fault_at(0x2000) && !writes);retry=0;
 race=1;assert(fault_at(0x2000)==-EFAULT && !writes);race=0;target->revoked=false;
 wr=1;s->flags=1;assert(fault_at(0x2000)==-EFAULT && !writes);
 wr=0;assert(!fault_at(0x2000) && last==(unsigned long)target->pages[1]);
 s->flags=0;logging=1;assert(!fault_at(0x3000) && !(last&1) && !dirty);
 wr=1;assert(!fault_at(0x3000) && (last&1) && dirty==1);
 wr=0;ex=1;assert(!fault_at(0x4000) && (last&2) && writes==4);
 puts("PASS simulated Stage-2 fault, revoke before lock, retry, permissions, logging and page choice");
}
int main(void){''').replace(' assert(!rk_fault(&fault)', ' test_s2(&slot);\n assert(!rk_fault(&fault)')
ftr=(d/'rk_ftr.c').read_text()
ftr=ftr[ftr.index('bool rk_ftr_match('):]
cpu="""#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
typedef unsigned long u64;
typedef unsigned int u32;
struct arm64_ftr_bits {unsigned int shift,width;};
static const struct arm64_ftr_bits fields[]={{4,4},{16,8},{0,0}};
static struct {u32 id; const struct arm64_ftr_bits *bits; u64 value;} ids[26];
static u64 raw[26];
#define rk_raw(id) raw[id]
#define arm64_ftr_mask(b) (((1UL<<(b)->width)-1)<<(b)->shift)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*a))
#define WARN_ON_ONCE(x) assert(!(x))
#define system_supports_32bit_el0() true
"""+ftr+"""
int main(void){
 for(int i=0;i<26;i++){ids[i].id=i;ids[i].bits=fields;raw[i]=~0UL;}
 assert(rk_ftr_match(true));
 for(int i=0;i<26;i++){
  assert(rk_read_ftr(i)==0xff00f0UL);
  raw[i]^=1;assert(rk_ftr_match(false));
  raw[i]^=16;assert(!rk_ftr_match(false));
  raw[i]^=16;assert(rk_read_ftr(i)==0xff00f0UL);
 }
 puts("PASS simulated feature matching, masked differences and immutable snapshot");
}
"""
with tempfile.TemporaryDirectory() as td:
 p=Path(td)
 (p/'linux').mkdir()
 (p/'linux/kref.h').touch()
 for test in (src,cpu):
  subprocess.run(['cc','-I'+str(p),'-Iport','-Wall','-Werror','-fsanitize=address,undefined','-no-pie','-x','c','-','-o',str(p/'check')],input=test,text=True,check=True)
  subprocess.run([str(p/'check')],env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0',UBSAN_OPTIONS='halt_on_error=1'),check=True)
