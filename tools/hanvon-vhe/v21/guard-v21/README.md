# Hanvon #57 Guard V2.1 安全检查快照

以下保留构建前的检查记录。后续已在 #57 上加载并启动四核 Alpine 和 Windows PE，详见[实机记录](../README.md)。实验性 sealed_memfd 没有用于这两项测试。

**共享匿名后端未实现。** 参考树 `mm/shmem.c` 的 `shmem_zero_setup` 使用 `shmem_kernel_file_setup`，带 S_PRIVATE，初始封印只有 F_SEAL_SEAL。该标志也用于其他内核对象，故仅作排除条件。`mm/memfd.c` 使用普通 `shmem_file_setup`。即使开启 sealed_memfd，也拒绝内核私有对象。沿用 V2 补丁和测试文件名，补丁从 V1 一次应用。

反例：线程 A 通过 `mm/madvise.c:madvise_remove` 取得文件引用并释放 mmap_sem；线程 B 验证 VMA 和页 P 后进入 Guest；A 调用 vfs_fallocate 打洞，宿主再次访问可得到新页 Q。持有 P 的引用不能让现有 Stage-2 自动转向 Q。#57 缺少宿主 MMU Notifier。放行前须证明所有失效路径都能同步阻止新访问、撤除旧翻译并完成跨核 TLB 失效，再释放旧页。主 RAM 和两块 Flash 均受此限制。

新增测试在分配后、发布前暂停缺页线程并关闭 VM fd 映射，检查候选页退还；另测私有对象、同地址换文件、同文件换地址、映射空洞、执行权限及大小变化。重新绑定检查只在注册时生效。模拟不覆盖实际打洞、TLB、回收、迁移或宿主运行时权限变化。完整 ABI 核对需包括 inode.i_flags。

基线：`villager1314/hanvon-rk3566-kvm`，`kvm-module` 的 `4bae8be42de0248d785578033e6934af247db2d0`，`tools/hanvon-vhe/guard`。保留原工程生成流程，追加 `scripts/guard-v2.patch`。`generated/port` 只包含修改文件快照，不是完整内核源码。

* VM fd 继续使用零偏移 MAP_SHARED、RW、非执行、CAP_SYS_RESOURCE。单对象最多 3838 MiB。模块加载参数 budget_mib 是全局预约预算，默认 2048 MiB，最高 3966 MiB，含两块 64 MiB Flash。超预算在建立映射时拒绝，已接受的映射没有更低的固定页上限。实际 RAM 由 QEMU -m 指定，BRIDGE_RAM_MIB 与其 MiB 数必须一致。只预分配索引，首次访问分配零页，已分配页保持到对象释放，不支持换出。预算不保证物理内存，宿主仍需空间，内存不足可能导致 SIGBUS 或 KVM_RUN 错误。此设备不建议选择最大值。
* 实验性 `sealed_memfd` 默认关闭。只允许先建立共享 RW 映射，再添加 `SEAL|SHRINK|GROW|FUTURE_WRITE`（0x17）的 shmem 整文件。按文件和页索引绑定，文件和已解析的页面持有独立引用。用户必须先删除内存槽，再修改映射或释放地址。没有宿主 MMU Notifier，不能自动追踪任意 HVA 操作。原子访问不能为未驻留的文件页执行睡眠式缺页；此时返回失败。仅适用于受信任的专用客户端，尚未验证 shmem 回收、迁移、并发撤销和内存压力。封印机制在 #57 上用 `probe.c` 独立检查过，没有在内核中验证 V2。
* 原版 Termux QEMU 11.1.4 实测拒绝 `memory-backend-memfd`，提示 `host lacks kvm mmu notifiers, -mem-path unsupported`。不要宣称支持 `KVM_CAP_SYNC_MMU`。QEMU 的 `seal=on` 也不等价于上述协议。当前仍需原 VM fd 适配方式。普通匿名内存没有开放。
* S1PTW 首次翻译缺页允许读只读 Flash 页表，不因原始访存是取指就开放描述符页的执行权限。真正的权限错误仍拒绝写入，表遍历不得当作 MMIO。尚未在 V2 真机上复验 EDK2。

## 离线复核

在解压目录运行 `python3 scripts/test-v2.py`，需要带 pthread 的 GCC。它编译实际源函数，用模拟内核 API 检查稀疏分配、并发、权限、撤销及页表访问。它不运行 ARM64 特权指令。`test-guard.py` 和 `test-ram.c` 的原始整套运行逻辑只适用于 V1；V2 测试复用后者的模拟定义。

完整构建仍需 Linux、ARM64 GCC、binutils、GNU patch、Python 3、宿主 GCC 及内核构建依赖。使用内核 `eb1ae8bbdf0b2d251ced7358cce1166069bb1982` 的一次性源码副本，复制 scripts 内文件到根目录。按基线从 Actions run 48101135163，artifact 16186636934 取得 out/kernel.config 和 out/Module.symvers（需满足 rebuild.sh 的哈希）。操作会改动副本头文件。

```sh
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=+ HOSTCFLAGS=-fcommon
cp out/kernel.config out/.config
make O=out olddefconfig
make O=out -j8 modules_prepare
bash rebuild.sh
python3 test-life.py
python3 layout-clean.py
python3 audit57.py stock.Image port/kvm.ko out/Module.symvers
```

完整模块需再次核查所有导入、版本、ABI（特别是 shmem_inode_info、file、inode 和 address_space）、初始化及失败回滚。不得以局部编译和模拟测试替代模块审核。未授权加载或卸载。
