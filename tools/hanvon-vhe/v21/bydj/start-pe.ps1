param([string]$ImageDir='/data/local/tmp/bydj-images',[switch]$ReplaceImage,[switch]$CheckOnly,[switch]$NoSound,[switch]$NoNet,[switch]$Direct,[switch]$UserGic2,[switch]$SilentUsbAudio,[switch]$AutoBoot,[switch]$StockDisplay,[switch]$VirtioNet)
if ($NoNet -and $VirtioNet) {throw 'Choose either -NoNet or -VirtioNet.'}
if ($NoSound -and $SilentUsbAudio) {throw 'Choose either -NoSound or -SilentUsbAudio.'}
$ErrorActionPreference='Stop'
function PushFile($src,$dest) {
    $ErrorActionPreference='Continue'
    & adb -s $serial push $src $dest
    if ($LASTEXITCODE) {throw "Push failed: $src"}
}
$serial=$env:ANDROID_SERIAL
if (!$serial) {throw 'Set ANDROID_SERIAL first'}
if ($ImageDir -cnotmatch '^/data/local/tmp/[a-zA-Z0-9_-]+$') {throw 'Use a dedicated directory under /data/local/tmp'}
$iso=Join-Path $PSScriptRoot 'BYDJ-PE-V1.5.2-arm64.iso'
$so=Join-Path $PSScriptRoot '..\review57\bridge-v2\bridge-v2.so'
$ih='2815ce29c40e62a0c24dc9d0e26be449b83ea3a1ac22107d75230163a27ff43d'
$sh='e71f3109703cacb32ab3f1fc1758631e14151bb416d3ab38bafe89953770b073'
$prefix='/data/data/com.termux/files/usr'
$q="$prefix/bin/qemu-system-aarch64"
$bios="$prefix/share/qemu/edk2-aarch64-code.fd"
$vars="$ImageDir/vars.fd"
$template='/data/local/tmp/hanvon-alpine/vars.fd'
$pa="$prefix/tmp/bydj-pulse"
function RootCmd([string]$cmd) {
    & adb -s $serial shell "su -c '$cmd'"
    if ($LASTEXITCODE -ne 0) {throw "Device command failed: $cmd"}
}
if ((Get-FileHash $so).Hash -ne $sh) {throw 'Local hash mismatch'}
$remoteIso="$ImageDir/BYDJ-PE-V1.5.2-arm64.iso"
$installed=RootCmd "if ! test -e $remoteIso; then echo missing; elif test -f $remoteIso && sha256sum $remoteIso | grep -q ^$ih; then echo valid; else echo invalid; fi"
if ($installed -eq 'invalid' -and !$ReplaceImage) {throw 'Remote ISO failed verification. Use -ReplaceImage to reinstall.'}
if ($installed -ne 'valid' -or $ReplaceImage) {
    if ((Get-FileHash $iso).Hash -ne $ih) {throw 'Local hash mismatch'}
}
if ((RootCmd 'uname -a') -notmatch ' 4\.19\.193\+ #57 .* aarch64$') {throw 'Wrong kernel'}
$termuxUid=RootCmd "stat -c %u $prefix/bin/qemu-system-aarch64"
if ($termuxUid -notmatch '^[1-9][0-9]{4,6}$') {throw 'Invalid Termux UID'}
if (!$StockDisplay) {
    $bios='/data/local/tmp/bydj-images/edk2-1080.fd'
    RootCmd "sha256sum $bios | grep -q ^3b36b94594826e9a22a565a3e1de2694638c970b3c68ca7b582268c863f11e96"
    Write-Host 'PE firmware: 1920x1080 RAMFB (use -StockDisplay for original firmware)'
}
RootCmd "set -e; test -x $q; test -r $bios; test ! -L $vars; if test -e $vars; then test -f $vars && stat -c %s $vars | grep -qx 67108864 || exit 1; else test -r $template; fi; test -c /dev/kvm; grep -qx live /sys/module/kvm/initstate; grep -qx 2048 /sys/module/kvm/parameters/budget_mib; grep -qx N /sys/module/kvm/parameters/sealed_memfd"
$refs=[int](RootCmd 'cat /sys/module/kvm/refcnt')
if ($VirtioNet) {
    $netcd='/data/local/tmp/bydj-images/netkvm-arm64.iso'
    RootCmd "sha256sum $netcd | grep -q ^00ad7f43e90fcf78c35e3289723bdd37d0bde813ca2360ee3ec96c5c01e1a297"
    Write-Host 'VirtIO PCI network: run net.cmd from the NETKVM CD in PE.'
}
$avail=[int]((RootCmd 'grep ^MemAvailable: /proc/meminfo') -split '\s+')[1]
$sound='disabled'
if ($SilentUsbAudio) {$sound='bypassed (USB audio with null backend)'}
if (!$NoSound -and !$SilentUsbAudio) {
    $who=if ($Direct) {"su $termuxUid"} else {'su'}
    $probe="for sock in $pa $prefix/tmp/pulse-*/native; do test -S `$sock || continue; if env HOME=/data/data/com.termux/files/home PULSE_COOKIE=/data/data/com.termux/files/home/.config/pulse/cookie $prefix/bin/pactl -s unix:`$sock info >/dev/null 2>&1; then echo `$sock; break; fi; done"
    $active=& adb -s $serial shell "$who -c '$probe'"
    if (!$active -and !$CheckOnly -and $refs -eq 0 -and $avail -ge 2359296) {
        Write-Host "Starting PulseAudio as ZeroTermux UID $termuxUid..."
        & adb -s $serial shell "su $termuxUid -c 'env HOME=/data/data/com.termux/files/home TMPDIR=$prefix/tmp PREFIX=$prefix PATH=$prefix/bin:/system/bin $prefix/bin/pulseaudio --start --exit-idle-time=-1'"
        if ($LASTEXITCODE) {throw 'ZeroTermux PulseAudio startup failed. Use -NoSound to run without audio.'}
        $active=& adb -s $serial shell "$who -c '$probe'"
    }
    $sound='unavailable'
    if (!$LASTEXITCODE -and $active -is [string] -and $active -cmatch "^$([regex]::Escape($prefix))/tmp/(bydj-pulse|pulse-[a-zA-Z0-9_-]+/native)$") {
        $pa=$active
        $sound='ready'
        Write-Host "PulseAudio connected: $pa"
    }
}
Write-Host "Files and module OK. KVM references: $refs; PulseAudio socket: $sound; MemAvailable: $avail KiB"
if ($CheckOnly) {return}
if ($refs -ne 0) {throw 'KVM busy. Power off Alpine from inside the guest first.'}
if ($avail -lt 2359296) {throw 'Less than 2304 MiB available on Android. Free memory first.'}
if (!$NoSound -and !$SilentUsbAudio -and $sound -ne 'ready') {throw 'No reachable PulseAudio server. Run pulseaudio --start --exit-idle-time=-1 in ZeroTermux or use -NoSound.'}
$stage=(& adb -s $serial shell 'mktemp -d /data/local/tmp/peup.XXXXXX').Trim()
if ($stage -cnotmatch '^/data/local/tmp/peup\.[a-zA-Z0-9]{6}$') {throw 'Bad staging path'}
$d=(RootCmd 'mktemp -d /data/local/tmp/pevm.XXXXXX').Trim()
if ($d -cnotmatch '^/data/local/tmp/pevm\.[a-zA-Z0-9]{6}$') {throw 'Bad run path'}
$forwarded=$false
$bootHelper=$null
try {
    PushFile $so "$stage/bridge.so"
    if ($installed -ne 'valid' -or $ReplaceImage) {
        Write-Host "Installing PE image into $ImageDir (one-time; requires about 835 MiB free)"
        PushFile $iso "$stage/pe.iso"
        RootCmd "set -e; mkdir -p $ImageDir; test -w $ImageDir; rm -f $remoteIso.part; cp $stage/pe.iso $remoteIso.part; sha256sum $remoteIso.part | grep -q ^$ih; chmod 644 $remoteIso.part; mv -f $remoteIso.part $remoteIso"
        $installed='valid'
    }
    # Link the same flash into the private run directory. Cleanup only unlinks this name.
    RootCmd "set -e; test -r $remoteIso; cp $stage/bridge.so $d/bridge.so; sha256sum $d/bridge.so | grep -q ^$sh; grep -qx 0 /sys/module/kvm/refcnt; if test ! -e $vars; then cp $template $d/vars.fd; stat -c %s $d/vars.fd | grep -qx 67108864; ln $d/vars.fd $vars; else test ! -L $vars; ln $vars $d/vars.fd; fi; chmod 600 $d/bridge.so $d/vars.fd"
    if ($Direct) {RootCmd "chown ${termuxUid}:$termuxUid $d/bridge.so $d/vars.fd $d"}
    & adb -s $serial forward --no-rebind tcp:5901 tcp:5901
    if ($LASTEXITCODE) {throw 'ADB port 5901 already in use'}
    $forwarded=$true
    $cmd="env HOME=/data/data/com.termux/files/home PULSE_COOKIE=/data/data/com.termux/files/home/.config/pulse/cookie BRIDGE_RAM_MIB=1920 LD_PRELOAD=$d/bridge.so $q -machine virt,gic-version=3 -accel kvm -cpu host -smp 4 -m 1920M -nodefaults -no-reboot -bios $bios -drive if=pflash,unit=1,format=raw,file=$d/vars.fd -display none -vnc 127.0.0.1:1 -device ramfb -serial file:$d/uart.log -monitor stdio -device qemu-xhci,id=xhci -device usb-kbd,bus=xhci.0 -device usb-tablet,bus=xhci.0 -drive if=none,id=cd,file=$remoteIso,format=raw,media=cdrom,readonly=on -device usb-storage,bus=xhci.0,drive=cd,bootindex=1"
    if ($UserGic2) {
        $cmd=$cmd.Replace('-machine virt,gic-version=3 -accel kvm ', '-machine virt,gic-version=2 -accel kvm,kernel-irqchip=off ')
        if (!$cmd.Contains('kvm,kernel-irqchip=off ')) {throw 'Failed to select userspace GICv2'}
    }
    if ($VirtioNet) {
        # Boot from USB, not PXE. Keep the optional PCI ROM out of Guard's RAM slots.
        $cmd+=' -netdev user,id=nat0 -device virtio-net-pci,disable-legacy=on,romfile=,netdev=nat0'
        $cmd+=" -drive if=none,id=netcd,file=$netcd,format=raw,media=cdrom,readonly=on -device usb-storage,bus=xhci.0,drive=netcd,serial=NETKVM"
    } elseif (!$NoNet) {$cmd+=' -netdev user,id=nat0 -device usb-net,bus=xhci.0,netdev=nat0'}
    if (!$NoSound) {
        $backend=if ($SilentUsbAudio) {'none,id=audio0'} else {"pa,id=audio0,server=unix:$pa"}
        $cmd+=" -audiodev $backend -device usb-audio,bus=xhci.0,audiodev=audio0"
    }
    Write-Host 'VNC: 127.0.0.1 port 5901 (loopback only, no password). At (qemu) type: sendkey ret'
    if ($Direct) {
        $check="su $termuxUid -c 'test -r $remoteIso && test -r $d/bridge.so && test -r $d/vars.fd && test -w $d/vars.fd && test -w $d && test -r /dev/kvm && test -w /dev/kvm'"
        & adb -s $serial shell $check
        if ($LASTEXITCODE) {throw 'QEMU user lacks access to image, temporary files or /dev/kvm'}
    }
    if ($AutoBoot) {
        $bootHelper=Start-Process -FilePath python -ArgumentList @("`"$PSScriptRoot\auto_boot.py`"",$serial,$d) -NoNewWindow -PassThru
    }
    if ($Direct) {
        & adb -s $serial shell "su $termuxUid -c '$cmd'"
    } else {
        & adb -s $serial shell -tt "su -c '$cmd'"
    }
    if ($LASTEXITCODE) {throw "QEMU/adb exited: $LASTEXITCODE"}
} finally {
    if ($bootHelper -and !$bootHelper.HasExited) {Stop-Process -InputObject $bootHelper -ErrorAction SilentlyContinue}
    if ($forwarded) {& adb -s $serial forward --remove tcp:5901}
    & adb -s $serial shell "rm -f $stage/bridge.so $stage/pe.iso; rmdir $stage"
    RootCmd "if test -f $d/uart.log; then tail -30 $d/uart.log; fi; rm -f $d/bridge.so $d/vars.fd $d/uart.log; rmdir $d"
}
