"""Exercise the actual V2 C helpers under a userspace kernel API shim."""
from pathlib import Path
import os,subprocess,tempfile
here=Path(__file__).resolve().parent
port=here/'port' if (here/'port').exists() else here.parent/'generated/port'
mmu=(port/'v/arm/mmu.c').read_text()
main=(port/'v/kvm_main.c').read_text()
def fun(s,signature):
    a=s.index(signature)
    return s[a:s.index('\n}',a)+2]
src=(here/'test-ram.c').read_text().split('#include "rk_ram.inc"')[0]
src=src.replace('struct rk_ram *rk_ram;', 'struct rk_ram *rk_ram; int flags; unsigned long base_gfn;')
src=src.replace('int mmu_notifier;', 'int mmu_notifier; unsigned long mmu_notifier_seq;')
src=src.replace('struct file {struct kvm *private_data;};','')
src=src.replace('void *vm_private_data,','struct file *vm_file; void *vm_private_data,')
src=src.replace('int refs,poison;', 'int refs,poison; unsigned char bytes[4096];')
src=src.replace('live==4','live>=0').replace('live++;','__atomic_add_fetch(&live,1,__ATOMIC_SEQ_CST);')
src=src.replace('if(live==fail_at)','if(__atomic_load_n(&live,__ATOMIC_SEQ_CST)==fail_at)')
src=src.replace('live--;','__atomic_sub_fetch(&live,1,__ATOMIC_SEQ_CST);')
src+=r'''
#include <pthread.h>
#include <string.h>
#ifdef _WIN32
typedef long long loff_t;
#endif
typedef unsigned long gfn_t;
typedef pthread_mutex_t spinlock_t;
#define spin_lock_init(x) pthread_mutex_init(x,NULL)
#define spin_lock_irqsave(x,f) do{(f)=0;pthread_mutex_lock(x);}while(0)
#define spin_unlock_irqrestore(x,f) do{(void)(f);pthread_mutex_unlock(x);}while(0)
#undef spin_lock
#undef spin_unlock
#define spin_lock(x) pthread_mutex_lock(x)
#define spin_unlock(x) pthread_mutex_unlock(x)
#define spin_lock_irq(x) ((void)0)
#define spin_unlock_irq(x) ((void)0)
#define smp_load_acquire(p) __atomic_load_n(p,__ATOMIC_ACQUIRE)
#define smp_store_release(p,x) __atomic_store_n(p,x,__ATOMIC_RELEASE)
#define PAGE_SIZE 4096
#define in_atomic() 0
#define irqs_disabled() 0
#define KVM_MEMSLOT_INVALID 2
#define memslot_is_readonly(s) ((s)->flags&1)
#define page_address(p) ((p)->bytes)
static int dirty;
#define mark_page_dirty_in_slot(s,g) dirty++
#define module_param_named(...)
#define FMODE_WRITE 2
#define VM_PFNMAP 512
#define F_SEAL_SEAL 1
#define F_SEAL_SHRINK 2
#define F_SEAL_GROW 4
#define F_SEAL_WRITE 8
#define F_SEAL_FUTURE_WRITE 16
#define S_ISREG(x) ((x)==1)
#define SHMEM_I(i) (i)
#define file_inode(f) ((f)->f_mapping->host)
#define i_size_read(i) ((i)->size)
#define IS_ERR(x) (!(x))
#define PTR_ERR(x) (-ENOMEM)
struct inode {int i_mode; unsigned seals; long long size; int internal;};
#define IS_PRIVATE(i) ((i)->internal)
struct mapping {int a_ops; struct inode *host;};
struct file {struct kvm *private_data; int f_op,f_mode,refs; struct mapping *f_mapping;};
static struct inode node={1,23,16384};
static struct mapping map={5,&node};
static struct file file={&vm,7,2,1,&map};
static struct file ref={NULL,7,2,0,&map};
#define get_file(f) ((f)->refs++)
#define fput(f) ((f)->refs--)
static struct file *shmem_file_setup(const char *n,int i,int f){get_file(&ref);return &ref;}
static int reads;
#define shmem_read_mapping_page_gfp(m,i,f) (reads++,page_alloc())
#define set_page_dirty_lock(p) ((void)0)
static pthread_barrier_t pause_alloc;
static int pause_enabled;
static struct page *delayed_alloc(void){
    struct page *p=page_alloc();
    if(pause_enabled){
        pthread_barrier_wait(&pause_alloc);
        pthread_barrier_wait(&pause_alloc);
    }
    return p;
}
#undef alloc_page
#define alloc_page(x) delayed_alloc()
#include <rk_ram.inc>
'''
src+=fun(main,'static int rk_copy(')
src+=r'''
struct kvm_mmu_memory_cache {int dummy;};
struct kvm_vcpu {int walk,insn,write;struct kvm *kvm;
 struct {struct kvm_mmu_memory_cache mmu_page_cache;} arch;};
#define FSC_PERM 12
#define kvm_vcpu_abt_iss1tw(v) ((v)->walk)
#define kvm_vcpu_trap_is_iabt(v) ((v)->insn)
#define kvm_vcpu_dabt_iswrite(v) ((v)->write)
'''
src+=fun(mmu,'static bool kvm_is_write_fault(')
src+=r'''
typedef unsigned long long phys_addr_t,kvm_pfn_t,pgprot_t,pte_t;
static pte_t pte;
#define kvm_vcpu_trap_is_exec_fault(v) ((v)->insn && !(v)->walk)
#define KVM_MEM_READONLY 1
#define PAGE_S2 0
#define KVM_S2_FLAG_LOGGING_ACTIVE 1
#define VM_BUG_ON(x) assert(!(x))
#define kvm_err(...) ((void)0)
#define memslot_is_logging(s) ((s)->flags&4)
#define smp_rmb() ((void)0)
#define page_to_pfn(p) ((unsigned long long)(size_t)(p))
#define pfn_pte(p,t) ((p)|(t))
#define kvm_s2pte_mkwrite(p) ((p)|1)
#define kvm_s2pte_mkexec(p) ((p)|2)
#define mark_page_dirty(k,g) dirty++
#define clean_dcache_guest_page(p,s) ((void)0)
#define invalidate_icache_guest_page(p,s) ((void)0)
#define stage2_is_exec(k,i) false
#define mmu_notifier_retry(k,s) ((k)->mmu_notifier_seq!=(s))
#define mmu_topup_memory_cache(m,a,b) ((void)(m),0)
#define stage2_set_pte(k,m,i,p,f) ((void)(f),pte=*(p),0)
#undef spin_lock
#undef spin_unlock
#define spin_lock(p) ((void)0)
#define spin_unlock(p) ((void)0)
'''
src+=fun(mmu,'static int user_mem_abort(')
src+=r'''
static struct kvm_memory_slot s={.userspace_addr=4096,.npages=4};
static pthread_barrier_t barrier;
static void *late_fault(void *p){return rk_slot_lookup(&s,3,true);}
static void *race(void *p){
    pthread_barrier_wait(&barrier);
    return rk_slot_lookup(&s,3,true);
}
int main(void){
    struct kvm_vcpu cpu={1,1,0};
    struct vm_fault fault={&v,3,NULL};
    unsigned char b=57;
    pthread_t threads[4];
    void *result;
    vm.mm=other.mm=&vm;
    v=(struct vm_area_struct){.vm_start=4096,.vm_end=20480,
       .vm_flags=VM_READ|VM_WRITE|VM_SHARED,.vm_mm=vm.mm};
    assert(!kvm_is_write_fault(&cpu,4));
    assert(kvm_is_write_fault(&cpu,FSC_PERM));
    cpu=(struct kvm_vcpu){0,0,1};
    assert(kvm_is_write_fault(&cpu,4));
    cpu.insn=1;assert(!kvm_is_write_fault(&cpu,4));
    puts("PASS S1PTW translation vs permission, actual data write and execute");
    permitted=0;assert(rk_mmap(&file,&v)==-EPERM);permitted=1;
    fail_array=1;assert(rk_mmap(&file,&v)==-ENOMEM && !rk_pages);fail_array=0;
    rk_pages=RK_LIMIT-2;assert(rk_mmap(&file,&v)==-ENOMEM && rk_pages==RK_LIMIT-2);rk_pages=0;
    assert(!rk_create(&vm,4096,RK_OBJECT_LIMIT+1) && !rk_pages);
    assert(!rk_mmap(&file,&v) && !live && rk_pages==4);
    assert(rk_bind(&other,&s)<0 && !rk_bind(&vm,&s));
    cpu=(struct kvm_vcpu){.walk=1,.insn=1,.kvm=&vm};
    s.flags=1;
    assert(!user_mem_abort(&cpu,0,&s,4096,4) && pte && !(pte&3));
    assert(user_mem_abort(&cpu,0,&s,4096,FSC_PERM)==-EFAULT);
    cpu.walk=0;
    assert(!user_mem_abort(&cpu,0,&s,4096,FSC_PERM) && (pte&3)==2);
    cpu.insn=0;cpu.write=1;
    assert(user_mem_abort(&cpu,0,&s,4096,FSC_PERM)==-EFAULT);
    s.flags=4;cpu.write=0;
    assert(!user_mem_abort(&cpu,0,&s,4096,4) && !(pte&1) && !dirty);
    cpu.write=1;assert(!user_mem_abort(&cpu,0,&s,4096,FSC_PERM) && (pte&1) && dirty==1);
    puts("PASS simulated Stage-2 walk R/XN, ROM execute RX, write denial and logging");
    s.flags=0;dirty=0;rk_close(&v);rk_put(s.rk_ram);s.rk_ram=NULL;
    assert(!rk_mmap(&file,&v) && !rk_bind(&vm,&s));
    assert(!rk_slot_page(&s,4));
    fail_at=0;assert(rk_fault(&fault)==VM_FAULT_SIGBUS && !live);fail_at=-1;
    pthread_barrier_init(&barrier,NULL,4);
    for(int k=0;k<64;k++){
        for(int i=0;i<4;i++)assert(!pthread_create(&threads[i],NULL,race,NULL));
        for(int i=0;i<4;i++){
            pthread_join(threads[i],&result);
            assert(result && result==s.rk_ram->pages[3]);
        }
        assert(live==1 && !s.rk_ram->pages[0]);
        if(k!=63){
            rk_close(&v);rk_put(s.rk_ram);s.rk_ram=NULL;
            assert(!live && !rk_pages);
            assert(!rk_mmap(&file,&v) && !rk_bind(&vm,&s));
        }
    }
    assert(!rk_fault(&fault) && fault.page==s.rk_ram->pages[3]);put_page(fault.page);
    assert(!rk_copy(&s,3,&b,4095,1,true,false) && dirty==1);
    b=0;assert(!rk_copy(&s,3,&b,4095,1,false,true) && b==57);
    s.flags=1;assert(rk_copy(&s,2,&b,4095,1,true,false)<0 && live==1);s.flags=0;
    rk_close(&v);assert(!rk_slot_page(&s,3) && rk_fault(&fault)==VM_FAULT_SIGBUS);
    rk_put(s.rk_ram);s.rk_ram=NULL;assert(!live && !rk_pages);
    puts("PASS 64 x four-thread first touch, sparse release, quota, OOM, dirty, RO, revoke");
    assert(!rk_mmap(&file,&v) && !rk_bind(&vm,&s));
    pthread_barrier_init(&pause_alloc,NULL,2);pause_enabled=1;
    assert(!pthread_create(&threads[0],NULL,late_fault,NULL));
    pthread_barrier_wait(&pause_alloc);
    rk_close(&v);
    pthread_barrier_wait(&pause_alloc);
    pthread_join(threads[0],&result);pause_enabled=0;
    assert(!result && !s.rk_ram->pages[3] && !live);
    rk_put(s.rk_ram);s.rk_ram=NULL;assert(!rk_pages);
    puts("PASS revoke between allocation and publication");
    v.vm_ops=NULL;v.vm_file=&file;v.vm_flags=VM_READ|VM_WRITE|VM_SHARED;
    assert(rk_bind(&vm,&s)<0);rk_memfd=true;
    node.internal=1;
    for(int i=0;i<32;i++){
        node.seals=i;
        assert(rk_bind(&vm,&s)==-EOPNOTSUPP && !s.rk_ram && !rk_pages);
    }
    node.internal=0;
    s.userspace_addr=0;assert(rk_bind(&vm,&s)<0);s.userspace_addr=4096;
    v.vm_flags|=VM_EXEC;assert(rk_bind(&vm,&s)<0);v.vm_flags&=~VM_EXEC;
    node.size--;assert(rk_bind(&vm,&s)<0);node.size++;
    assert(!ref.refs && file.refs==1 && !reads);
    puts("PASS private shmem rejection, gap, execute and size mismatch");
    for(int i=0;i<32;i++){
        node.seals=i;
        if(i!=23)assert(rk_bind(&vm,&s)<0 && !s.rk_ram);
    }
    node.seals=23;file.f_op=1;assert(rk_bind(&vm,&s)<0);file.f_op=7;
    assert(!rk_bind(&vm,&s) && !rk_bind(&vm,&s) && file.refs==2);
    struct file replacement=file;
    v.vm_file=&replacement;assert(rk_bind(&vm,&s)==-EFAULT);v.vm_file=&file;
    v.vm_start+=4096;v.vm_end+=4096;s.userspace_addr+=4096;
    assert(rk_bind(&vm,&s)==-EFAULT);
    v.vm_start-=4096;v.vm_end-=4096;s.userspace_addr-=4096;
    assert(rk_copy(&s,2,&b,0,1,false,true)<0 && !reads);
    assert(!rk_copy(&s,2,&b,0,1,true,false) && reads==1);
    assert(rk_slot_lookup(&s,2,true)==s.rk_ram->pages[2] && reads==1);
    rk_put(s.rk_ram);assert(file.refs==1 && !ref.refs && !live && !rk_pages);
    puts("PASS sealed file admission, identity, atomic miss, pin and release");
}
'''
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    (d/'linux').mkdir()
    for n in ('kref.h','shmem_fs.h'):(d/'linux'/n).touch()
    exe=d/('v2.exe' if os.name=='nt' else 'v2')
    subprocess.run(['gcc','-std=gnu11','-pthread','-O2','-Wall','-Werror','-Wno-unused-variable',
                    '-I'+str(d),'-I'+str(port),'-x','c','-','-o',str(exe)],input=src,text=True,check=True)
    subprocess.run([exe],check=True,timeout=20)
