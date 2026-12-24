# 汉王 RK3566 VHE 离线分支

禁止加载。本轮在 18 项干净构建基础上增量编译。vhe.py 和 window.py 重新应用后逐项核对改动文件一致。未在设备运行，未从全新目录复跑整包。
源码 https://github.com/villager1314/hanvon-rk3566-kvm/commit/eb1ae8bbdf0b2d251ced7358cce1166069bb1982
基线 https://github.com/villager1314/hanvon-rk3566-kvm/actions/runs/48101135163 的 artifact 16186636934。使用其中 out/kernel.config 和 out/Module.symvers。仅在一次性干净副本操作，脚本会改源码。将压缩包 scripts 下面的文件直接复制到源码根目录。Linux GCC 14 和 binutils 2.44。
```sh
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=+ HOSTCFLAGS=-fcommon
cp out/kernel.config out/.config
make O=out olddefconfig
make O=out -j8 modules_prepare
bash rebuild.sh
python3 audit57.py stock.Image port/kvm.ko out/Module.symvers
python3 layout-clean.py
```
原厂 #57 只用作离线导出表参照，版本匹配不保证运行正确。VHE 要求运行时 CurrentEL 为 EL2 且内核识别 VHE。没有 nVHE 回退。保留 SSBD、CPU 特性和 MMU 真实依赖。
切换窗口包含系统寄存器、定时器、VGIC、FPSIMD。正常退出及取消进入均在恢复抢占前释放。MMIO 请求按任务识别，WFI 唤醒延迟到下一次加载时恢复定时器。移除调度 notifier 并未证明等价，需审查热插拔、跨核定时器读取、迁移、抢占统计、寄存器及异常向量恢复、PM 失败清理和并发。未包含 OpenCode 专用内存后端，不能去掉 MMU 通知。没有启动 Windows 或测试四 vCPU。
