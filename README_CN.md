# KVM-Reborn

**在汉王墨水屏阅读器上，用原厂 Android 内核和 KVM 硬件加速启动 Windows 11 ARM64 PE 与 Alpine Linux。**

[English](README.md) · [实测源码与启动脚本](https://github.com/villager1314/hanvon-rk3566-kvm/tree/c3b803cbe159bd8e14f0ce18bb996e8d72686e6a/tools/hanvon-vhe/v21) · [编译与安全说明](https://github.com/villager1314/hanvon-rk3566-kvm/blob/kvm-module/tools/hanvon-vhe/v21/guard-v21/README.md)

![汉王 RK3566 上从 QEMU、Bridge V2 到独立 KVM 模块和 EL2 的运行路径](docs/kvm-reborn.png)

这台汉王 N10Touch 原本没有可用的 `/dev/kvm`。我们为它的原厂内核构建了独立模块 `kvm.ko`，通过 `LD_PRELOAD` 兼容层运行原版 ZeroTermux QEMU 11.1.4。整个过程无需刷入新的启动镜像，SELinux 保持 Enforcing。

> **适配范围：** 仅验证汉王 N10Touch、RK3566、Android 11、Linux `4.19.193+ #57`。需要 root、可用的 EL2/VHE 和匹配的内核 ABI。同款芯片或相同版本号不足以判断模块能否通用，错误加载可能导致设备崩溃重启。

## 实机结果

| 客体系统 | 虚拟处理器 | 内存 | 中断控制器 | 验证结果 |
|---|---:|---:|---|---|
| Windows 11 ARM64 PE · BYDJ 1.5.2 | 4 | 1920 MiB | 用户态 GICv2 | VNC 显示 1920 × 1080 桌面，任务管理器识别四核 |
| Alpine Linux 3.22.8 · aarch64 | 4 | 512 MiB | 内核 GICv3 | 登录成功，CPU `0–3` 在线 |

PE 内的 CPU-Z ARM64 1.05（测试版本 17.01.64）单线程 **55.2**，四线程 **208.2**，约为单线程的 **3.77 倍**。这是一轮多核扩展测试；缺少同负载裸机对照，无法据此计算虚拟化损耗。

## 关键实现

* [Guard V2.1](https://github.com/villager1314/hanvon-rk3566-kvm/blob/kvm-module/tools/hanvon-vhe/v21/guard-v21/generated/port/rk_ram.inc)：原厂内核缺少跟踪任意用户态映射变化所需的 MMU Notifier。模块通过 VM 文件描述符管理客体内存，首次访问才分配物理页，已分配页保留至对象释放。
* [Bridge V2](https://github.com/villager1314/hanvon-rk3566-kvm/tree/kvm-module/tools/hanvon-vhe/v21/review57/bridge-v2)：识别指定版本 QEMU 的 RAM 与 Flash 映射请求，将其转到 VM 文件描述符。默认预约预算 2048 MiB，包含两块各 64 MiB 的 Flash。实际物理内存仍需为 Android 留出余量。
* [PE 启动工具](https://github.com/villager1314/hanvon-rk3566-kvm/tree/kvm-module/tools/hanvon-vhe/v21/bydj)：独立的 EDK2 1080p 固件副本、持久化 UEFI 变量、自动引导和 VirtIO 网卡。禁用网卡可选的 PXE ROM，避免额外的 256 KiB 内存槽导致启动失败。

## 从哪里开始

源码位于 `kvm-module` 分支的 `tools/hanvon-vhe/v21/`。建议先看[构建与启动指南](https://github.com/villager1314/hanvon-rk3566-kvm/tree/kvm-module/tools/hanvon-vhe/v21)。仓库不包含 Windows 镜像、第三方驱动二进制和预编译模块。

使用 Git、Python 3.11+ 和支持 pthread 的 GCC，可在新目录中只检出项目部分，运行离线测试：

```sh
git clone --filter=blob:none --sparse --single-branch -b kvm-module https://github.com/villager1314/hanvon-rk3566-kvm.git
cd hanvon-rk3566-kvm
git sparse-checkout set tools/hanvon-vhe/v21
cd tools/hanvon-vhe/v21
python3 guard-v21/scripts/test-v2.py
python3 review57/bridge-v2/test_sparse.py
```

这些测试使用模拟内核 API，不加载模块，也无法验证真实中断时序。PE 在两种 GIC 配置下启动表现不同，根因仍需控制变量排查。声音和网络也需要更多重复测试。

欢迎提交其他设备的移植记录。请写明机型、内核构建号、配置与失败位置，并移除设备序列号等个人信息。

[原始 Linux 内核说明](README) · [许可证](COPYING)
