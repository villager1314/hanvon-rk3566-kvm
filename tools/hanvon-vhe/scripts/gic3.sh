set -eu
sed -i '/vgic-v4.o/d' port/Makefile
sed -i '/kvm_vgic_v4_.*doorbell(vcpu);/d' port/v/arm/arm.c
cd port/v/arm/vgic
sed -i '28d;565d;586,591c\	kvm_vgic_global_state.has_gicv4 = false;' vgic-v3.c
sed -i '318,322d;360,361d' vgic-init.c
sed -i '/WARN_ON(vgic_v4_.*hwstate(vcpu));/d' vgic.c
sed -i '319c\		return -EOPNOTSUPP;
366d
369i\	if (irq->hw) return -EOPNOTSUPP;
373,385c\	return 0;
676,677c\		WARN_ON_ONCE(ite->irq->hw);
1192,1193d
1716,1722d' vgic-its.c
sed -i '1619,1657d' ../arm.c
