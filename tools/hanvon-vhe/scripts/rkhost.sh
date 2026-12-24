set -eu
cp rkhost.c port/
echo 'kvm-y += rkhost.o' >>port/Makefile
sed -i '/^int kvm_timer_hyp_init(bool has_gic)$/i extern int rk_timer_info(struct arch_timer_kvm_info *info);
s/^	struct arch_timer_kvm_info \*info;$/	static struct arch_timer_kvm_info local;\n	struct arch_timer_kvm_info *info = \&local;/
s/^	info = arch_timer_get_kvm_info();$/	err = rk_timer_info(info);\n	if (err)\n		return err;/' port/v/arm/arch_timer.c
sed -i '/^int kvm_vgic_hyp_init(void)$/i extern int rk_gic_info(struct gic_kvm_info *info);
s/^	const struct gic_kvm_info \*gic_kvm_info;$/	static struct gic_kvm_info local;\n	struct gic_kvm_info *gic_kvm_info = \&local;/
 /gic_kvm_info = gic_get_kvm_info();/,+2c\	ret = rk_gic_info(gic_kvm_info);\n	if (ret)\n		return ret;' port/v/arm/vgic/vgic-init.c
