set -e
mkdir -p port
cp -r arch/arm64/kvm port/a
cp -r virt/kvm port/v
cp arch/arm64/kernel/asm-offsets.c port/offs.c
sed -i '278s/ifdef CONFIG_PREEMPT_NOTIFIERS/if defined(CONFIG_PREEMPT_NOTIFIERS) || defined(PORT_KVM)/' include/linux/preempt.h
sed -i '18i #ifdef PORT_KVM\n#include <port_mn.h>\n#endif' include/linux/mmu_notifier.h
sed -n '22,220p;226,231p' include/linux/mmu_notifier.h >port/port_mn.h
sed -i 's/defined(CONFIG_MMU_NOTIFIER)/defined(PORT_KVM)/g' include/linux/kvm_host.h port/v/kvm_main.c
sed -i 's/static int __init sys_reg_genericv8_init/int __init sys_reg_genericv8_init/; /late_initcall(sys_reg_genericv8_init)/d' port/a/sys_regs_generic_v8.c
sed -i '/int rc = kvm_init/i\	extern int sys_reg_genericv8_init(void);\n	sys_reg_genericv8_init();' port/v/arm/arm.c
sed "s|@ROOT@|$PWD|g" Kbuild.template >port/Makefile
sed -i 's/^#ifdef CONFIG_PREEMPT_NOTIFIERS/#if defined(PORT_KVM) || defined(CONFIG_PREEMPT_NOTIFIERS)/' include/linux/kvm_host.h
sed -i '562,585c module_param(group0_trap,bool,0);\nmodule_param(group1_trap,bool,0);\nmodule_param(common_trap,bool,0);\nmodule_param(gicv4_enable,bool,0);' port/v/arm/vgic/vgic-v3.c
sed -i '1727c\	int rc = sys_reg_genericv8_init();\n	if (rc) return rc;' port/v/arm/arm.c
sed -i 's/int rc = kvm_init(/rc = kvm_init(/;s/static int arm_init(void)/static int __init arm_init(void)/' port/v/arm/arm.c
make O=out M=$PWD/port offs.s
sed -nE 's/^\.ascii "->((VCPU_|CPU_GP_|CPU_USER_|CPU_FP_|HOST_CONTEXT_)[A-Z0-9_]+) ([0-9]+).*/#define \1 \3/p' port/offs.s >port/offset.h
test "$(wc -l <port/offset.h)" = 9
echo "asflags-y += -include $PWD/port/offset.h" >>port/Makefile
echo "ccflags-y += -include $PWD/port/offset.h" >>port/Makefile
