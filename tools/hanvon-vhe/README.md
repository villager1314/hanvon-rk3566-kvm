> 最新真机验证版本：[Guard 源码、构建说明及 ARM64 测试](guard/README.md)。以下为旧版离线记录。

# 汉王 #57 VHE 实验版，限离线审阅

请勿加载。对比上轮 hanvon57-vhe-a55.zip，此版取消了最后三个宿主导入，但缩小了可接受的内存类型。没有恢复通用 Linux MMU notifier API。没有修改原厂内核或设备，未验证模块加载、设备节点、EL2 执行、四 vCPU 并发或 Windows。

## CPU 特性

final3.py 从目标树 arch/arm64/kernel/cpufeature.c 提取 26 个 KVM ID 寄存器的字段表。首次采样屏蔽未定义字段，其余核必须逐字段一致。要求四核在线并覆盖 possible mask，支持 AArch32 EL0。保留上轮严格的 A55、VHE 和 SSBS 准入条件。启用 CPU 和电源恢复时重新检查。与原内核对异构核取安全交集的策略不同，这里遇到差异就拒绝。尚未证明原厂启动时的修正、能力编号和可见字段完全一致。没有独占物理核。

## 受限内存协议

ram.py 将 rk_ram.inc 和 rk_ram.h 接入 KVM。VM 所属进程以具备 CAP_SYS_RESOURCE 的身份在 VM fd 上使用共享读写 mmap，偏移为零。长度按页对齐。原型在映射时按需申请整个区域的独立零页，所有 VM 合计上限 2 GiB，未预留物理内存。此上限是实验选择。大块申请持有 mmap_sem，尚需评估内存压力和延迟。用户侧按 KVM_SET_USER_MEMORY_REGION 登记该映射或连续子区间。拒绝其他 VM、匿名 RAM、跨 VMA、可执行映射及扩展。QEMU 需适配 RAM、ROM 和固件分配，目前无法直接使用默认内存后端。

每个 slot 保留独立引用。Stage-2 缺页按所属对象选择基础页，禁止把复用后的 HVA 重新转换成别的 PFN。VMA 关闭在 mmu_lock 下置撤销标志，调用原生 KVM invalidate_range_start/end 路径撤销对应映射。缺页在锁内复查撤销标志。slot 删除和 VM 销毁走原生 Stage-2 清理，最后引用消失后释放页面。用户空间应先停 vCPU、删除内存槽再解除映射。尚未验证并发取消映射、HVA 软件访问、mprotect、进程异常退出、TLB 广播、硬件内存错误以及所有中断与电源回滚路径。不要将其用于不受信任的 Guest。

## 验证范围

在上轮已准备的内核树重新应用 final3.py 和 ram.py 后清理模块对象并交叉编译。没有从全新源码重跑内核准备。233 个 ELF 外部导入全在 #57 导出表内，含 module_layout 共 234 个 CRC 一致。私有 kvm_memory_slot 增加了指针，八项原有布局检查不覆盖该结构和所有宿主类型。未改 CRC。测试直接提取部分 C 函数并模拟内核 API、锁、寄存器输入及页表操作，没有真实并发或硬件测试。测试启用 ASan 和 UBSan，因沙箱 ptrace 限制关闭 LeakSanitizer，另用引用计数检查回滚。

## 复现

源码 https://github.com/villager1314/hanvon-rk3566-kvm/commit/eb1ae8bbdf0b2d251ced7358cce1166069bb1982
基线 https://github.com/villager1314/hanvon-rk3566-kvm/actions/runs/48101135163 的 artifact 16186636934。取 out/kernel.config 和 out/Module.symvers。将 scripts 内容复制到一次性源码副本根目录，脚本会修改头文件。使用 Linux GCC 14 和 binutils 2.44，另需用户持有的原厂 stock.Image。review.patch 仅供检查上轮生成树的差异，不要重复应用。

```sh
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=+ HOSTCFLAGS=-fcommon
cp out/kernel.config out/.config
make O=out olddefconfig
make O=out -j8 modules_prepare
bash rebuild.sh
python3 audit57.py stock.Image port/kvm.ko out/Module.symvers
python3 layout-clean.py
python3 test-a55.py
python3 test-zero.py
```
