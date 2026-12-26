set -eu
# Original Kconfig restored by notify-test.sh. Keep the selected native features for this test only.
for spec in init/Kconfig:PREEMPT_NOTIFIERS mm/Kconfig:MMU_NOTIFIER; do
 f=${spec%:*}; k=${spec#*:}
 sed -i "/^config $k$/a\\	default y # notifier-test" "$f"
done
trap 'sed -i "/# notifier-test/d" init/Kconfig mm/Kconfig' EXIT
mkdir nativecheck
cp -r port/{a,v} nativecheck/
cp port/{offs.c,rkhost.c,insn_local.c,local_helpers.c,sve_local.S,hyp.lds} nativecheck/
find nativecheck -type f \( -name '*.o' -o -name '.*.cmd' \) -delete
sed 's@/port@/nativecheck@g;s/-DPORT_KVM //g;/include .*offset.h/d' port/Makefile >nativecheck/Makefile
sed -i 's/defined(PORT_KVM) \&\& defined(KVM_ARCH_WANT_MMU_NOTIFIER)/(defined(PORT_KVM) || defined(CONFIG_MMU_NOTIFIER)) \&\& defined(KVM_ARCH_WANT_MMU_NOTIFIER)/g' include/linux/kvm_host.h nativecheck/v/kvm_main.c
make O=ntest -j8 modules_prepare kernel/sched/core.o mm/mmu_notifier.o mm/memory.o kernel/fork.o
make O=ntest M=$PWD/nativecheck offs.s
sed -nE 's/^\.ascii "->((VCPU_|CPU_GP_|CPU_USER_|CPU_FP_|HOST_CONTEXT_)[A-Z0-9_]+) ([0-9]+).*/#define \1 \3/p' nativecheck/offs.s >nativecheck/offset.h
test "$(wc -l <nativecheck/offset.h)" = 9
echo "asflags-y += -include $PWD/nativecheck/offset.h" >>nativecheck/Makefile
echo "ccflags-y += -include $PWD/nativecheck/offset.h" >>nativecheck/Makefile
make O=ntest M=$PWD/nativecheck -j8 modules
${CROSS_COMPILE}nm -u nativecheck/kvm.o |awk '{print $NF}'|grep -E '^(preempt|mmu)_notifier_' |sort >notify-imports.txt
${CROSS_COMPILE}nm ntest/kernel/sched/core.o ntest/mm/mmu_notifier.o|awk '/ __ksymtab_(mmu|preempt)_notifier_/{sub(/^__ksymtab_/,"",$NF);print $NF}'|sort >notify-exports.txt
test "$(wc -l <notify-imports.txt)" = 6
test -z "$(comm -23 notify-imports.txt notify-exports.txt)"
${CROSS_COMPILE}nm -u ntest/mm/memory.o |grep __mmu_notifier >notify-mm.txt
