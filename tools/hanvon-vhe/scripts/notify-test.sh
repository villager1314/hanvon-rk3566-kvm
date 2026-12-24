set -eu
# Run only in a temporary source copy. Select existing native notifier implementations.
mkdir -p ntest
cp out/kernel.config ntest/.config
for spec in init/Kconfig:PREEMPT_NOTIFIERS mm/Kconfig:MMU_NOTIFIER; do
 f=${spec%:*}; k=${spec#*:}
 sed -i "/^config $k$/a\\	default y # notifier-test" "$f"
done
trap 'sed -i "/# notifier-test/d" init/Kconfig mm/Kconfig' EXIT
make O=ntest olddefconfig
grep -Ex 'CONFIG_(PREEMPT_NOTIFIERS|MMU_NOTIFIER)=y' ntest/.config
make O=ntest -j6 kernel/sched/core.o mm/mmu_notifier.o mm/memory.o kernel/fork.o
