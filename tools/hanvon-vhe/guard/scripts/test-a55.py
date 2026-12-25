"""Host-only branch tests of the generated policy, with simulated CPU inputs."""
from pathlib import Path
import subprocess,tempfile
s=Path('port/v/arm/arm.c').read_text()
def function(sig):
    i=s.index(sig)
    return s[i:s.index('\n}',i)+2]+'\n'
src="""#include <stdbool.h>
#include <assert.h>
#define CONFIG_CPU_PM 1
#define ARM64_SSBS 34
#define ARM64_SSBD 30
#define ID_AA64PFR1_SSBS_SHIFT 4
#define ID_AA64PFR1_SSBS_PSTATE_ONLY 1
#define ID_AA64PFR1_SSBS_PSTATE_INSNS 2
static unsigned bits, field;
#define is_kernel_in_hyp_mode() (bits&1)
#define has_vhe() (bits&2)
#define read_cpuid_id() (0x412fd050U ^ ((bits>>2)&1))
#define cpus_have_const_cap(x) (bits & ((x)==34 ? 8 : 16))
#define read_sysreg_s(x) (field<<4)
#define cpuid_feature_extract_unsigned_field(x,y) (((x)>>(y))&15)
static int regerr, unregs;
static bool rk_pm_registered;
#define cpu_pm_register_notifier(x) regerr
#define cpu_pm_unregister_notifier(x) (++unregs)
"""
for sig in ['static bool rk_vhe_cpu_ok(void)','static int hyp_cpu_pm_init(void)','static void hyp_cpu_pm_exit(void)']:
    src+=function(sig)
src+="""
int main(void) {
    for(bits=0;bits<32;bits++)
        for(field=0;field<16;field++)
            assert(rk_vhe_cpu_ok()==(bits==11 && (field==1 || field==2)));
    regerr=-12;
    assert(hyp_cpu_pm_init()==-12);
    hyp_cpu_pm_exit();
    assert(!unregs && !rk_pm_registered);
    regerr=0;
    assert(!hyp_cpu_pm_init() && rk_pm_registered);
    hyp_cpu_pm_exit();
    hyp_cpu_pm_exit();
    assert(unregs==1 && !rk_pm_registered);
}
"""
with tempfile.TemporaryDirectory() as d:
    exe=d+'/test'
    subprocess.run(['cc','-Wall','-Werror','-x','c','-','-o',exe],input=src,text=True,check=True)
    subprocess.run([exe],check=True)
print('PASS simulated policy 512 cases, PM register failure, success and repeated cleanup')
