"""Compile the actual init/exit control flow against a fault-injection shim."""
from pathlib import Path
import tempfile,subprocess
def fn(file,name):
 s=(Path('port')/file).read_text()
 i=s.index(name)
 return s[i:s.index('\n}',i)+2]+'\n'
a='v/arm/arm.c'
t='v/arm/arch_timer.c'
g='v/arm/vgic/vgic-init.c'
m='v/kvm_main.c'
code=r'''
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <errno.h>
#include <stdint.h>
static int fail,steps;
static unsigned long active;
static int take(int n){
 assert(!(active&(1UL<<n)));
 if(++steps==fail)return -EIO;
 active|=1UL<<n;return 0;
}
static void drop(int n){assert(active&(1UL<<n));active&=~(1UL<<n);}
struct module {int unused;};
struct kvm_vcpu {int dummy;};
struct gic_kvm_info {int maint_irq,type;struct {int start;} vcpu;};
struct arch_timer_kvm_info {int virtual_irq; struct counter {int cc;} timecounter;};
static struct counter *timecounter;
static struct {int maint_irq,gicv3_cpuif;} kvm_vgic_global_state;
static struct {struct module *owner;} kvm_chardev_ops,kvm_vm_fops,kvm_vcpu_fops;
static int host_vtimer_irq,host_vtimer_irq_flags,has_gic_active_state,vgic_v3_cpuif_trap;
static bool rk_forwarded,vgic_present;
static void *kvm_vcpu_cache;
#define GIC_V2 2
#define GIC_V3 3
#define IRQF_TRIGGER_LOW 1
#define IRQF_TRIGGER_HIGH 2
#define CPUHP_AP_KVM_ARM_VGIC_INIT_STARTING 4
#define CPUHP_AP_KVM_ARM_TIMER_STARTING 7
#define KVM_DEV_TYPE_ARM_VGIC_ITS 2
#define KVM_DEV_TYPE_ARM_VGIC_V3 1
#define kvm_unregister_device_ops(x) drop(x)
#define kvm_err(...)
#define kvm_info(...)
#define kvm_debug(...)
#define WARN_ON(x) assert(!(x))
#define static_branch_enable(x) (*(x)=1)
#define static_branch_disable(x) (*(x)=0)
#define static_branch_unlikely(x) (*(x))
#define rk_gic_info(x) ((x)->type=3,(x)->maint_irq=3,0)
#define rk_timer_info(x) ((x)->virtual_irq=5,(x)->timecounter.cc=1,0)
#define vgic_v2_probe(x) (-EINVAL)
static int probe(void){if(take(1))return -EIO;if(take(2)){drop(1);return -EIO;}return 0;}
#define vgic_v3_probe(x) probe()
#define request_percpu_irq(n,...) take(n)
#define cpuhp_setup_state(n,...) take(n)
#define cpuhp_remove_state(n) drop(n)
#define synchronize_irq(n) assert(!(active&(1UL<<((n)==3?4:7))))
#define free_percpu_irq(n,...) drop(n)
#define irq_get_trigger_type(n) 1
#define kvm_get_running_vcpus() ((void*)1)
static int affinity(void *p){if(p)return take(6);assert(!(active&(1UL<<7)));drop(6);return 0;}
#define irq_set_vcpu_affinity(n,x) affinity(x)
#define hyp_cpu_pm_init() take(0)
#define hyp_cpu_pm_exit() drop(0)
#define kvm_coproc_table_init() ((void)0)
#define kvm_arch_init(x) init_subsystems()
#define kvm_irqfd_init() take(8)
#define kvm_irqfd_exit() drop(8)
#define zalloc_cpumask_var(...) (!take(9))
#define free_cpumask_var(x) drop(9)
#define kvm_arch_hardware_setup() take(10)
#define kvm_arch_hardware_unsetup() drop(10)
#define for_each_online_cpu(i) for(i=0;i<4;i++)
#define smp_call_function_single(...) (++steps==fail?-EIO:0)
#define cpuhp_setup_state_nocalls(...) take(11)
#define cpuhp_remove_state_nocalls(...) drop(11)
#define register_reboot_notifier(x) take(12)
#define unregister_reboot_notifier(x) drop(12)
#define kmem_cache_create_usercopy(...) (take(13)?NULL:(void*)1)
#define kmem_cache_destroy(x) drop(13)
#define kvm_async_pf_init() take(14)
#define kvm_async_pf_deinit() drop(14)
#define kvm_vfio_ops_init() take(15)
#define kvm_vfio_ops_exit() drop(15)
#define register_syscore_ops(x) (active|=1UL<<16)
#define unregister_syscore_ops(x) drop(16)
#define kvm_init_debug() (active|=1UL<<17)
#define debugfs_remove_recursive(x) drop(17)
#define misc_register(x) take(18)
#define misc_deregister(x) drop(18)
#define on_each_cpu(...) ((void)0)
#define rcu_barrier() ((void)0)
'''
for f,n in [(g,'static void rk_drop_vgic_devices('),(g,'static void rk_drop_maint_irq('),(g,'void rk_vgic_exit('),(g,'int kvm_vgic_hyp_init('),(t,'static void rk_drop_timer_irq('),(t,'void rk_timer_exit('),(t,'int kvm_timer_hyp_init('),(a,'static int init_subsystems('),(a,'void kvm_arch_exit('),(m,'int kvm_init(void *opaque'),(m,'void kvm_exit(void)')]:
 code+=fn(f,n)
code+='''
int main(void){
 int count=0;
 for(fail=1;fail<50;fail++){
  steps=0;
  if(!kvm_init(NULL,1,1,NULL)){
   assert(fail==steps+1 && active==((1UL<<19)-1));
   kvm_exit(); count=steps;
  }
  assert(!active && !rk_forwarded && !vgic_present && !has_gic_active_state && !kvm_vgic_global_state.gicv3_cpuif);
  if(count)break;
 }
 assert(count>=20);
 printf("PASS %d injected init failures and successful simulated shutdown, no held registrations\\n",count);
}
'''
def run(code):
 with tempfile.TemporaryDirectory() as d:
  exe=d+'/test'
  subprocess.run(['cc','-Wall','-Werror','-x','c','-','-o',exe],input=code,text=True,check=True)
  subprocess.run([exe],check=True)
run(code)
run(r'''
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned long gfn_t;
typedef unsigned short u16;
enum kvm_mr_change {KVM_MR_CREATE,KVM_MR_FLAGS_ONLY,KVM_MR_MOVE,KVM_MR_DELETE};
struct kvm_memory_slot {unsigned long base_gfn,npages,userspace_addr;int flags,id,arch;void *dirty_bitmap,*rk_ram;};
struct kvm_memslots {struct kvm_memory_slot s;};
struct kvm {struct kvm_memslots *slots;};
struct kvm_userspace_memory_region {unsigned long slot,guest_phys_addr,memory_size,userspace_addr,flags;};
#define PAGE_SIZE 4096
#define PAGE_SHIFT 12
#define KVM_MEM_LOG_DIRTY_PAGES 1
#define KVM_MEM_READONLY 2
#define KVM_MEMSLOT_INVALID 4
#define KVM_MEM_SLOTS_NUM 1
#define KVM_ADDRESS_SPACE_NUM 1
#define KVM_USER_MEM_SLOTS 1
#define KVM_MEM_MAX_NR_PAGES 4096
#define access_ok(...) 1
#define check_memory_region_flags(x) 0
#define __kvm_memslots(k,i) ((k)->slots)
#define id_to_memslot(t,i) (&(t)->s)
#define kvm_for_each_memslot(slt,t) for(slt=&(t)->s;slt;slt=NULL)
#define kvm_arch_create_memslot(...) 0
#define kvm_create_dirty_bitmap(x) 0
#define kvzalloc(n,g) calloc(1,n)
#define kvfree free
static int pubs,flushes,reject;
#define kvm_arch_prepare_memory_region(...) (reject?-EFAULT:0)
static struct kvm_memslots *install_new_memslots(struct kvm *k,int i,struct kvm_memslots *s){
 struct kvm_memslots *old=k->slots;k->slots=s;pubs++;return old;
}
#define kvm_arch_flush_shadow_memslot(k,s) (flushes++)
#define update_memslots(t,n) ((t)->s=*(n))
#define kvm_arch_commit_memory_region(...) ((void)0)
#define kvm_free_memslot(...) ((void)0)
'''+fn(m,'int __kvm_set_memory_region(')+r'''
int main(void){
 struct kvm k={calloc(1,sizeof(struct kvm_memslots))};
 struct kvm_userspace_memory_region r={0,8192,4096,4096,1};
 k.slots->s=(struct kvm_memory_slot){1,1,4096,1,0,0,&k,&k};
 struct kvm_memslots *old=k.slots;
 reject=1;
 assert(__kvm_set_memory_region(&k,&r)==-EFAULT);
 assert(!pubs && !flushes && k.slots==old && old->s.base_gfn==1 && old->s.flags==1 && old->s.dirty_bitmap==&k);
 reject=0;assert(!__kvm_set_memory_region(&k,&r));
 assert(pubs==2 && flushes==1 && k.slots->s.base_gfn==2 && k.slots->s.rk_ram==&k);
 free(k.slots);puts("PASS MOVE rejection preserves old snapshot, dirty bitmap and RAM; success publishes twice");
}
''')
arm=(Path('port')/a).read_text()
regs=arm[arm.index('struct rk_host_regs {'):arm.index('static DEFINE_PER_CPU(struct rk_host_regs')]
run(r'''
#include <assert.h>
#include <stdio.h>
#include <stdbool.h>
#include <errno.h>
#include <string.h>
typedef unsigned long u64;
struct notifier_block {int unused;};
static int cpu,bad,lost;
static bool kvm_arm_hardware_enabled[4];
enum {vtcr_el2,cnthctl_el2,cntvoff_el2,cntv_cval,cntv_ctl,hcr_el2,mdcr_el2,hstr_el2,pmuserenr_el0,pmselr_el0,vmpidr_el2,vttbr_el2,N};
static u64 values[4][N], original[4][N];
#define this_cpu_ptr(x) (&rk_host[cpu])
#define read_sysreg(x) values[cpu][x]
#define read_sysreg_el0 read_sysreg
#define write_sysreg(v,x) (values[cpu][x]=(v))
#define write_sysreg_el0 write_sysreg
#define __this_cpu_read(x) x[cpu]
#define __this_cpu_write(x,v) (x[cpu]=(v))
#define HCR_VM 1
#define ARCH_TIMER_CTRL_ENABLE 1
#define rk_vhe_cpu_ok() (!bad)
#define rk_ftr_match(x) true
#define rk_ich_save() 0
#define rk_ich_restore() ((void)0)
#define isb() ((void)0)
#define dsb(x) ((void)0)
#define cpu_hyp_reinit() (values[cpu][0]=42,values[cpu][1]=43)
#define rk_cpu_lost() (lost++)
#define CPU_PM_ENTER 0
#define CPU_PM_EXIT 1
#define CPU_PM_ENTER_FAILED 2
#define NOTIFY_OK 1
#define NOTIFY_DONE 0
'''+regs+'static struct rk_host_regs rk_host[4];\n'+''.join(fn(a,x) for x in ['static void rk_save_run(','static void rk_restore_run(','int kvm_arch_hardware_enable(','void kvm_arch_hardware_disable(','static int hyp_init_cpu_pm_notifier('])+r'''
int main(void){
 for(cpu=0;cpu<4;cpu++)for(int j=0;j<N;j++)original[cpu][j]=values[cpu][j]=cpu*100+j*2;
 for(cpu=0;cpu<4;cpu++)assert(!kvm_arch_hardware_enable());
 for(int n=0;n<10000;n++){
  cpu=(n*3)%4;
  rk_save_run();
  for(int j=mdcr_el2;j<N;j++)values[cpu][j]=777;
  rk_restore_run();
  hyp_init_cpu_pm_notifier(NULL,CPU_PM_ENTER,NULL);
  assert(!memcmp(values[cpu],original[cpu],sizeof(values[cpu])));
  hyp_init_cpu_pm_notifier(NULL,n%3?CPU_PM_EXIT:CPU_PM_ENTER_FAILED,NULL);
  assert(kvm_arm_hardware_enabled[cpu]);
 }
 cpu=2;hyp_init_cpu_pm_notifier(NULL,CPU_PM_ENTER,NULL);bad=1;
 hyp_init_cpu_pm_notifier(NULL,CPU_PM_EXIT,NULL);
 assert(lost==1 && !kvm_arm_hardware_enabled[cpu]);
 for(cpu=0;cpu<4;cpu++)kvm_arch_hardware_disable();
 assert(!memcmp(values,original,sizeof(values)));
 puts("PASS 10000 sequential simulated register/PM cycles across four CPUs and failed resume");
}
''')
run(r'''
#include <assert.h>
#include <stdio.h>
#include <stdbool.h>
struct task_struct {int cpu;};
struct pid {struct task_struct *task;};
struct kvm_vcpu {int cpu;bool waiting,guest;struct pid *pid;};
static int kicks,rcu,local,awakes;
#define kvm_vcpu_wake_up(v) ((v)->waiting ? (++awakes,true) : false)
#define kvm_arch_vcpu_should_kick(v) ((v)->guest)
#define rcu_read_lock() (++rcu)
#define rcu_read_unlock() (--rcu)
#define rcu_dereference(x) (x)
#define pid_task(p,t) ((p)->task)
static void kick_process(struct task_struct *t){assert(rcu==1 && t->cpu==local);kicks++;}
struct irq {bool level;};
struct arch_timer_context {bool loaded;struct irq irq;unsigned long cnt_cval,cntvoff;};
static struct arch_timer_context *timer;
static int reads,depth;
static struct kvm_vcpu *running;
#define u64 unsigned long
#define u32 unsigned
#define READ_ONCE(v) (v)
#define preempt_disable() (++depth)
#define preempt_enable() (--depth)
#define vcpu_vtimer(v) timer
#define kvm_arm_get_running_vcpu() running
#define read_sysreg_el0(x) (++reads,5)
#define ARCH_TIMER_CTRL_ENABLE 1
#define ARCH_TIMER_CTRL_IT_STAT 4
#define ARCH_TIMER_CTRL_IT_MASK 2
#define kvm_timer_irq_can_fire(t) true
#define kvm_phys_timer_read() 100
'''+fn(m,'void kvm_vcpu_kick(struct kvm_vcpu *vcpu)\n{')+fn(t,'static bool kvm_timer_should_fire(struct arch_timer_context *timer_ctx)\n{')+r'''
int main(void){
 struct task_struct task={0};
 struct pid pid={&task};
 struct kvm_vcpu v={-1,false,true,&pid};
 struct arch_timer_context a={.loaded=true},b={.loaded=true};
 for(int i=0;i<4;i++){
  task.cpu=local=i;
  for(v.cpu=-1;v.cpu<4;v.cpu++)kvm_vcpu_kick(&v);
 }
 v.waiting=true;kvm_vcpu_kick(&v);
 v.waiting=false;v.guest=false;kvm_vcpu_kick(&v);
 v.guest=true;v.pid=NULL;kvm_vcpu_kick(&v);
 assert(!rcu && kicks==20 && awakes==1);
 running=&v;timer=&a;
 assert(!kvm_timer_should_fire(&b) && !reads && !depth);
 b.irq.level=true;assert(kvm_timer_should_fire(&b) && !reads && !depth);
 assert(kvm_timer_should_fire(&a) && reads==1 && !depth);
 running=NULL;assert(!kvm_timer_should_fire(&a) && reads==1 && !depth);
 puts("PASS simulated migrated runner, waiting/idle/missing PID and remote CNTV owner checks");
}
''')
