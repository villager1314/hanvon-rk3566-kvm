# 汉王 RK3566 #57：Guard V2.1、Bridge V2 和 ARM64 PE

针对原厂 Android 11、Linux `4.19.193+ #57` 的实验记录。V1 保留在同级 `../guard/`。本目录只发布源码，不包含厂商镜像、Windows、第三方驱动、设备标识、预编译模块或用户的 UEFI 变量。

## 实机记录

* 原版 ZeroTermux QEMU 11.1.4，KVM / EL2 VHE，`-cpu host -smp 4`。Bridge V2 用 `LD_PRELOAD` 将指定的 RAM 和两块 Flash 映射到 VM fd。没有开放普通匿名内存，也不声明 `KVM_CAP_SYNC_MMU`。
* Alpine 3.22.8：512 MiB、内核 GICv3，Guest 在线 CPU 0–3。BYDJ PE 1.5.2 ARM64：1920 MiB、用户态 GICv2、Windows 任务管理器显示四个处理器。尚未单独确认原 GICv3 启动停顿的根因。
* 默认 `budget_mib=2048` 含 128 MiB Flash，页在首次访问时分配。3838 MiB 为单个 RAM 对象的实现上限，需 3966 MiB 总预算，4 GB 机器不建议实际使用该值。
* `usb-net` 被这份 PE 绑定到 `usbser`。`-VirtioNet` 改用 `1af4:1041`，禁用可选的 PCI 启动 ROM，避免 Guard 拒绝额外的 256 KiB 内存槽。已实测 QEMU 枚举该网卡；请单独验证 DHCP、外网和扬声器。PulseAudio 曾出现音量、静音警告及一次原因未确定的 SIGBUS。

## 构建和准备

1. 参见 [Guard 构建记录](guard-v21/README.md)。只在专用测试机上操作；不匹配的内核模块可能使设备重启。需要可信 root、ADB、PowerShell、Python 3.11+、GCC 和 Zig。构建脚本不刷机，不自动卸载模块。启动器默认以 root 运行 QEMU，限可信镜像与本机用户，VNC 回环端口无口令。
2. 在本目录运行 `python guard-v21/scripts/test-v2.py`、`python review57/bridge-v2/test_sparse.py`、`python review57/bridge-v2/build.py`。后者默认从 PATH 取 `zig`，可用环境变量 `ZIG` 指定。脚本固定测试产物 SHA256；自己构建的版本须审核后更新对应哈希，勿关闭校验。
3. PowerShell 中设置 `$env:ANDROID_SERIAL='你的设备序列号'`。`review57/start-v21.ps1` 是 Alpine 启动和模块加载示例，使用 `$HOME\Downloads\kvm-guard-v21.ko` 和设备 `/data/local/tmp/hanvon-alpine/` 下的 `alpine.iso`、64 MiB `vars.fd`。已加载模块时用 `-Reuse`。启动 PE 前先正常退出 Alpine；PE 脚本要求模块已加载，`sealed_memfd=0`。
4. `bydj/build_iso.py` 使用 `pycdlib`，从自备的 BYDJ 光盘模板解出的 `bydj/tree/` 和 `bydj/data/boot/BOOT/boot.wim` 组装 ISO。首次启动上传到设备 `/data/local/tmp/bydj-images/`，随后复用，独立 `vars.fd` 用硬链接保留。首次安装请预留两份 ISO 的空间。自建 ISO 可能因时间戳产生不同哈希。
5. 1080p 可选：把匹配的 EDK2 202408 `edk2-aarch64-code.fd` 副本放到 `bydj/edk2-stock.fd`，运行 `python bydj/make_1080.py`。该脚本仅针对指定哈希的固件布局，生成单独的 `edk2-1080.fd`，不覆盖原文件。将生成文件放在设备 `/data/local/tmp/bydj-images/`，或启动时添加 `-StockDisplay` 跳过。
6. 网络可选：从 [Fedora virtio-win 0.1.302](https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/archive-virtio/virtio-win-0.1.302-1/) 的 `NetKVM/w11/ARM64/` 提取 `netkvm.cat`、`netkvm.inf`、`netkvm.sys`、`netkvmp.exe` 到 `bydj/netkvm/`，检查微软签名，运行 `python bydj/build_netcd.py`。把 `netkvm-arm64.iso` 放在设备 `/data/local/tmp/bydj-images/`，核对并按需更新生成镜像的 SHA256。网络和固件文件路径不随 `-ImageDir` 改变。

## 启动

```powershell
.\bydj\start-pe.ps1 -UserGic2 -VirtioNet -AutoBoot -CheckOnly
.\bydj\start-pe.ps1 -UserGic2 -VirtioNet -AutoBoot
```

连接 `127.0.0.1:5901`。进入桌面后运行 NETKVM 光盘上的 `net.cmd`。PE 重启后可能要重新加载驱动。`-NoSound` 移除声卡，`-SilentUsbAudio` 仅枚举声卡。`-AutoBoot` 在检测到 UEFI 开始 USB 引导后短时发送空格，需要进入固件设置时请省略。`paste-pe.ps1` 模拟美式键盘输入单行 ASCII，先切换英文输入并确认窗口焦点，再核对文字后手动回车。
