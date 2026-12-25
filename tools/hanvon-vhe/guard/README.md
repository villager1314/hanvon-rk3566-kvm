# Hanvon RK3566 #57 VHE Guard

实验版本，禁止强卸载。测试件 `kvm-guard.ko` SHA256：
`78a397265b23390bf43530eae4df193ec2e75c15ce4ae4ae5f09a5390e98ab43`。
本目录包含工程包中的脚本、补丁和生成的源文件，以及独立真机测试源码。未发布模块二进制，未验证可逐字节复现。

## 真机基础验证

原厂 #57，API 12。`tests/api.S` 以退出码返回版本，`empty.S` 输出四个小端有符号 64 位系统调用结果。
`tests/run.S` 使用同一 VM 的四个 vCPU、64 KiB 共享 RAM。先运行一个 vCPU，再让四个线程通过屏障后各运行一次，校验 MMIO 和 RAM 数据。
10 轮通过，共 50 次 KVM_RUN。未验证四个物理核心同时执行、长期稳定性、卸载、QEMU 或 Windows。
测试只适用于已完成风险评估并具备恢复手段的设备。测试程序需要外部超时保护。
`make -C tests` 仅编译，不部署。真机测试使用手工封装的 ARM64 ELF；
首次未声明不可执行栈时 RAM 映射返回 EINVAL，添加非执行 PT_GNU_STACK 后通过。

以下保留原工程包的变更及离线复现说明。请在一次性内核源码副本中操作。

## 相对 34577ac2 的变化

1. 核心、PM、GICv3、定时器及设备注册按阶段回退。定时器热插拔注册错误向上传递，退出时撤销 CPUHP，清 IRQ 转发，等待 IRQ 后释放。要求 GICv3 系统寄存器接口。最后发布 misc 设备。未注册可选的宿主 perf_guest_cbs，原厂实现缺少读者排空协议，Guest PMU 代码保留。IRQ 映射沿用原有 DT 查找策略，不销毁共享宿主 IRQ 映射。
2. 探测时不再对全核预写 VTCR/CNTHCTL。每核启用前检查资格和资源占用，保存 VTCR、CNTHCTL、CNTVOFF、虚拟定时器和 ICH 状态，停用及 PM 进入时恢复。VHE 执行、TLB 路径和 vCPU put 恢复各自借用的寄存器，PM 失败清通用掩码并阻止下一次进入。未证明所有异常出口或并发热插拔时序。
3. 软件读写、PFN 和 Stage-2 使用同一 slot 页索引。软件复制按页和撤销串行，跨页读写用同一 SRCU 快照。缓存读写重新按 GPA 查询，拒绝不能感知撤销的持久 PFN 映射缓存及原子 map 请求。不再声明 KVM_CAP_SYNC_MMU。已取得的页引用有独立寿命，仍需实机检查其在途访问和回收。
4. MOVE 先检查新位置和绑定再发布 INVALID，失败不动原槽。关闭后对象仍不可用。
5. kick 通过 RCU 下的 PID 定位运行线程，处理待办请求时检查 mode 和 CPU 发布顺序。WFI 检查待办请求。远端读取虚拟定时器使用已记录 IRQ 电平，可能滞后，须验证。四个 vCPU 共享调度，不绑核。
6. 四类 fd 均持有模块引用，普通 module_exit 调用 kvm_exit。等待工作队列、IRQ 和 RCU 的清理路径已接入。模拟测试无法证明没有迟到的回调。不得据此判断设备上已可安全卸载。

## 复现及审查

内核树 https://github.com/villager1314/hanvon-rk3566-kvm/commit/eb1ae8bbdf0b2d251ced7358cce1166069bb1982
采用 Actions run 48101135163 的 artifact 16186636934 中 out/kernel.config 和 out/Module.symvers。将本包 scripts 内的文件复制到一次性内核源码副本根目录。脚本会改动头文件。guard.patch 作用于上版生成的 port，由 rebuild.sh 自动应用。不要对原始 Linux 树单独套用。generated 仅供直接查看最终改动文件。需要 Linux、GNU patch、Python 3、宿主 cc 及 ASan/UBSan、ARM64 GCC 和 binutils。原厂 stock.Image 自备。

```sh
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=+ HOSTCFLAGS=-fcommon
cp out/kernel.config out/.config
make O=out olddefconfig
make O=out -j8 modules_prepare
bash rebuild.sh
python3 test-a55.py
python3 test-guard.py
python3 test-life.py
python3 layout-clean.py
aarch64-linux-gnu-strip --strip-debug -o kvm-guard.ko port/kvm.ko
python3 audit57.py stock.Image kvm-guard.ko out/Module.symvers
```

注册测试提取 C 控制流，用模拟内核 API 检查注册计数。四核测试为串行寄存器数组，GIC 保存、屏障和硬件访问均模拟。MOVE 模拟替换 prepare 和发布函数。内存测试模拟锁、页表和撤销插入点，因 ptrace 环境关闭 LeakSanitizer。请复核源代码和机器码，尤其是 IRQ affinity 清理失败、PM 与热插拔交错、宿主 FPSIMD 与 PMU、在途工作和卸载、地址复用及跨核 TLB。没有执行真实四核并发压力测试。

专用内存协议仍要求 VM fd 上零偏移共享 RW 映射和 CAP_SYS_RESOURCE，合计上限 2 GiB，普通匿名 RAM 不支持，未适配标准 QEMU 默认分配器。全区域 mprotect 与 Guest 权限一致性、每 VM 配额和大块分配延迟尚待解决。未启动 Windows。
