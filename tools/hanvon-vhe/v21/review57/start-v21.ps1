param([switch]$OldFirmware,[switch]$Reuse,[switch]$CheckOnly)
$ErrorActionPreference='Stop'
$serial=$env:ANDROID_SERIAL
if (!$serial) {throw 'Set ANDROID_SERIAL first'}
$ko="$HOME\Downloads\kvm-guard-v21.ko"
$so=Join-Path $PSScriptRoot 'bridge-v2\bridge-v2.so'
$kh='348fb8fbe258332775e203d946c3d1d36ae7cd40ccf917d0e2a779439e4847ec'
$sh='e71f3109703cacb32ab3f1fc1758631e14151bb416d3ab38bafe89953770b073'
function RootCmd([string]$cmd) {
    & adb -s $serial shell "su -c '$cmd'"
    if ($LASTEXITCODE -ne 0) {throw "Device command failed: $cmd"}
}
if ((Get-FileHash $ko).Hash -ne $kh -or (Get-FileHash $so).Hash -ne $sh) {throw 'Local hash mismatch'}
$img='/data/local/tmp/hanvon-alpine'
$prefix='/data/data/com.termux/files/usr'
$q="$prefix/bin/qemu-system-aarch64"
$bios="$prefix/share/qemu/edk2-aarch64-code.fd"
if ($OldFirmware) {$bios="$img/old.fd"}
if ((RootCmd 'uname -a') -notmatch ' 4\.19\.193\+ #57 .* aarch64$') {throw 'Wrong kernel'}
RootCmd "set -e; test -x $q; test -r $bios; test -r $img/vars.fd; test -r $img/alpine.iso"
if ($Reuse) {
    RootCmd 'set -e; test -c /dev/kvm; grep -qx live /sys/module/kvm/initstate; grep -qx 2048 /sys/module/kvm/parameters/budget_mib; grep -qx N /sys/module/kvm/parameters/sealed_memfd'
} else {
    RootCmd 'set -e; test ! -e /sys/module/kvm; test ! -e /dev/kvm; grep -qx 0 /proc/sys/kernel/modules_disabled; grep -qx 0-3 /sys/devices/system/cpu/online'
}
if ($CheckOnly) {Write-Host 'Preflight OK; no changes made.';return}
$stage=(& adb -s $serial shell 'mktemp -d /data/local/tmp/stage.XXXXXX').Trim()
if ($stage -cnotmatch '^/data/local/tmp/stage\.[a-zA-Z0-9]{6}$') {throw 'Bad staging path'}
$d=(RootCmd 'mktemp -d /data/local/tmp/guard21.XXXXXX').Trim()
if ($d -cnotmatch '^/data/local/tmp/guard21\.[a-zA-Z0-9]{6}$') {throw 'Bad run path'}
Write-Host "Temporary run directory: $d"
try {
    & adb -s $serial push $so "$stage/bridge.so"
    if ($LASTEXITCODE) {throw 'SO push failed'}
    RootCmd "set -e; cp $stage/bridge.so $d/bridge.so; sha256sum $d/bridge.so | grep -q ^$sh; cp $img/vars.fd $d/vars.fd"
    if (!$Reuse) {
        & adb -s $serial push $ko "$stage/kvm.ko"
        if ($LASTEXITCODE) {throw 'KO push failed'}
        RootCmd "set -e; cp $stage/kvm.ko $d/kvm.ko; sha256sum $d/kvm.ko | grep -q ^$kh; insmod $d/kvm.ko budget_mib=2048 sealed_memfd=0"
    }
    RootCmd 'set -e; grep -qx live /sys/module/kvm/initstate; test -c /dev/kvm; ls -l /dev/kvm; cat /sys/module/kvm/parameters/budget_mib'
    $cmd="env BRIDGE_RAM_MIB=512 LD_PRELOAD=$d/bridge.so $q -machine virt,gic-version=3 -accel kvm -cpu host -smp 4 -m 512M -nodefaults -display none -serial stdio -monitor none -no-reboot -bios $bios -drive if=pflash,unit=1,format=raw,file=$d/vars.fd -drive if=none,id=cd,file=$img/alpine.iso,format=raw,readonly=on -device virtio-blk-pci,drive=cd,bootindex=1"
    & adb -s $serial shell -tt "su -c '$cmd'"
    if ($LASTEXITCODE) {throw "QEMU/adb exited: $LASTEXITCODE"}
} finally {
    & adb -s $serial shell "rm -f $stage/bridge.so $stage/kvm.ko; rmdir $stage"
    RootCmd "rm -f $d/bridge.so $d/kvm.ko $d/vars.fd; rmdir $d"
}
