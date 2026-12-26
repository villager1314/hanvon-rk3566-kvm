# KVM-Reborn

**Windows 11 ARM64 PE and Alpine Linux on a Hanvon e-reader, accelerated by KVM on the stock Android kernel.**

[简体中文](README_CN.md) · [Tested source and launchers](https://github.com/villager1314/hanvon-rk3566-kvm/tree/c3b803cbe159bd8e14f0ce18bb996e8d72686e6a/tools/hanvon-vhe/v21) · [Build notes and limitations](https://github.com/villager1314/hanvon-rk3566-kvm/blob/kvm-module/tools/hanvon-vhe/v21/guard-v21/README.md)

![KVM-Reborn architecture: QEMU and Bridge V2 connect to Guard V2.1 through /dev/kvm on the RK3566.](docs/kvm-reborn.png)

The Hanvon N10Touch ships with Android 11 and an RK3566. Its stock kernel did not expose a working `/dev/kvm`. We loaded a device-specific `kvm.ko`, kept the installed kernel and QEMU binary, and booted two ARM64 guests with hardware virtualization. No boot image flash was required. SELinux stayed enforcing.

> **Compatibility:** tested only on the Hanvon N10Touch, Linux `4.19.193+ #57`, with root and usable EL2/VHE. A matching SoC or kernel version alone is insufficient. A module built for the wrong ABI can crash the host.

## What ran

| Guest | vCPUs | Guest RAM | Interrupt controller | Observed result |
|---|---:|---:|---|---|
| Windows 11 ARM64 PE · BYDJ 1.5.2 | 4 | 1920 MiB | QEMU GICv2 | Desktop over VNC at 1920 × 1080; four virtual processors in Task Manager |
| Alpine Linux 3.22.8 · aarch64 | 4 | 512 MiB | Kernel GICv3 | Login shell; CPUs `0–3` online |

**CPU-Z ARM64 1.05** (bench 17.01.64) reported **55.2** single-thread and **208.2** across four vCPUs in PE. That's **3.77×** scaling in one run. We have no matching bare-metal score to quantify virtualization overhead.

## Why the bridge matters

The stock kernel lacks the MMU notifier support needed to track changes to arbitrary userspace mappings. Guard therefore keeps guest memory under VM ownership. Bridge V2 is a small `LD_PRELOAD` library that redirects the expected QEMU RAM and flash allocations to the VM file descriptor. The module allocates pages on first access and retains them until release.

The default 2048 MiB reservation covers 1920 MiB of guest RAM and two 64 MiB flash regions. Reserve headroom for Android. The memory budget does not guarantee available physical pages.

## Explore the implementation

| Area | Source on `kvm-module` |
|---|---|
| VM memory ownership, sparse allocation and revocation | [Guard V2.1 memory code](https://github.com/villager1314/hanvon-rk3566-kvm/blob/kvm-module/tools/hanvon-vhe/v21/guard-v21/generated/port/rk_ram.inc) |
| QEMU 11.1.4 compatibility | [Bridge V2 and tests](https://github.com/villager1314/hanvon-rk3566-kvm/tree/kvm-module/tools/hanvon-vhe/v21/review57/bridge-v2) |
| EDK2 RAMFB, VirtIO Net and PE boot | [PE scripts](https://github.com/villager1314/hanvon-rk3566-kvm/tree/kvm-module/tools/hanvon-vhe/v21/bydj) |
| Reproduction and prerequisites | [Setup guide in Chinese](https://github.com/villager1314/hanvon-rk3566-kvm/tree/kvm-module/tools/hanvon-vhe/v21) |

### Run the offline tests

With Git, Python 3.11+ and GCC with pthreads, use a fresh directory:

```sh
git clone --filter=blob:none --sparse --single-branch -b kvm-module https://github.com/villager1314/hanvon-rk3566-kvm.git
cd hanvon-rk3566-kvm
git sparse-checkout set tools/hanvon-vhe/v21
cd tools/hanvon-vhe/v21
python3 guard-v21/scripts/test-v2.py
python3 review57/bridge-v2/test_sparse.py
```

These tests use simulated kernel APIs. They do not load a module or validate hardware interrupt timing. The launchers require a trusted rooted device and separate guest media. Windows images, drivers and compiled modules are not included.

## Open questions

* What explains the PE startup difference between the GIC configurations? A controlled comparison is still needed.
* Can other stock kernels expose enough compatible symbols and EL2 support? Port reports should include the device, kernel build, configuration and observed failure, with serial numbers removed.
* Audio and networking need additional repeatability tests. The VirtIO launcher disables the optional PXE ROM to avoid an extra unsupported KVM memory slot.

The original [Linux kernel README](README) and [license](COPYING) remain in this branch.
