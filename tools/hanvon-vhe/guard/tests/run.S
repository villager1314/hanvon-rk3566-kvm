.text
.global _start
_start:
    sub sp,sp,#1024
    mov x28,sp
    mov x0,#-100
    adr x1,path
    mov x2,#2
    mov x3,#0
    mov x8,#56
    svc #0
    tbnz x0,#63,fail
    mov x19,x0
    mov x1,#0xae04
    mov x2,#0
    bl ioctl
    mov x25,x0
    cmp x25,#4096
    b.lo fail
    mov x0,x19
    mov x1,#0xae01
    mov x2,#0
    bl ioctl
    mov x20,x0
    stp xzr,xzr,[x28]
    stp xzr,xzr,[x28,#16]
    mov x1,#0xaeaf
    movk x1,#0x8020,lsl #16
    mov x2,x28
    bl ioctl
    mov x21,#0
create:
    mov x0,x20
    mov x1,#0xae41
    mov x2,x21
    bl ioctl
    add x26,x28,x21,lsl #5
    str x0,[x26,#64]
    mov x1,#0xaeae
    movk x1,#0x4020,lsl #16
    mov x2,x28
    bl ioctl
    ldr x4,[x26,#64]
    mov x1,x25
    bl map
    str x0,[x26,#72]
    add x21,x21,#1
    cmp x21,#4
    b.ne create
    adr x1,initok
    bl log
    mov x4,x20
    mov x1,#65536
    bl map
    mov x22,x0
    adr x3,guest
    ldp x4,x5,[x3]
    stp x4,x5,[x22]
    ldp x4,x5,[x3,#16]
    stp x4,x5,[x22,#16]
    dc cvau,x22
    dsb ish
    ic ivau,x22
    dsb ish
    isb
    mov x3,#0x40000000
    stp xzr,x3,[x28,#32]
    mov x3,#65536
    stp x3,x22,[x28,#48]
    bl slot
    adr x1,ramok
    bl log
    mov x21,#0
setup:
    add x26,x28,x21,lsl #5
    mov x3,#0x40000000
    mov x4,#64
    bl reg
    mov x3,#0x3c5
    mov x4,#66
    bl reg
    mov x3,#0x10000000
    mov x4,#0
    bl reg
    mov x3,#0x40000000
    add x3,x3,#4096
    add x3,x3,x21,lsl #12
    mov x4,#2
    bl reg
    mov x3,#0x5700
    add x3,x3,x21
    mov x4,#4
    bl reg
    add x21,x21,#1
    cmp x21,#4
    b.ne setup
    adr x1,ready
    bl log
    mov x21,#0
    bl run
    adr x1,single
    bl log
    // Guest loops back to start after MMIO, no register reset needed.
    str wzr,[x22,#4096]
    str wzr,[x28,#256]
    mov x21,#1
spawn:
    mov x0,#0xf00
    movk x0,#1,lsl #16
    sub x1,x28,x21,lsl #10
    mov x2,#0
    mov x3,#0
    mov x4,#0
    mov x8,#220
    svc #0
    tbnz x0,#63,fail
    cbz x0,worker
    add x21,x21,#1
    cmp x21,#4
    b.ne spawn
    mov x21,#0
worker:
    add x7,x28,#256
1:  ldaxr w6,[x7]
    add w6,w6,#1
    stlxr w5,w6,[x7]
    cbnz w5,1b
2:  ldar w6,[x7]
    cmp w6,#4
    b.lo 2b
    bl run
    add x7,x28,#256
3:  ldaxr w6,[x7]
    add w6,w6,#1
    stlxr w5,w6,[x7]
    cbnz w5,3b
    cbz x21,parent
    mov x0,#0
    mov x8,#93
    svc #0
parent:
4:  ldar w6,[x7]
    cmp w6,#8
    b.ne 4b
    adr x1,multi
    bl log
    str xzr,[x28,#48]
    bl slot
    mov x0,x22
    mov x1,#65536
    bl unmap
    mov x21,#0
release:
    add x26,x28,x21,lsl #5
    ldr x0,[x26,#72]
    mov x1,x25
    bl unmap
    ldr x0,[x26,#64]
    bl close
    add x21,x21,#1
    cmp x21,#4
    b.ne release
    mov x0,x20
    bl close
    mov x0,x19
    bl close
    adr x1,done
    bl log
    mov x0,#0
    b exit
run:
    add x26,x28,x21,lsl #5
    ldp x0,x27,[x26,#64]
    mov x1,#0xae80
    mov x2,#0
    mov x8,#29
    svc #0
    cbnz x0,fail
    ldr w0,[x27,#8]
    cmp w0,#6
    b.ne fail
    ldr x0,[x27,#32]
    mov x3,#0x10000000
    cmp x0,x3
    b.ne fail
    ldr w0,[x27,#48]
    cmp w0,#4
    b.ne fail
    ldrb w0,[x27,#52]
    cmp w0,#1
    b.ne fail
    mov w3,#0x5701
    add w3,w3,w21
    ldr w0,[x27,#40]
    cmp w0,w3
    b.ne fail
    add x4,x22,x21,lsl #12
    ldr w0,[x4,#4096]
    cmp w0,w3
    b.ne fail
    ret
reg:
    mov x5,#0x6030000000000000
    orr x5,x5,#0x100000
    orr x5,x5,x4
    add x2,x28,#192
    add x6,x2,#16
    stp x5,x6,[x2]
    str x3,[x6]
    ldr x0,[x26,#64]
    mov x1,#0xaeac
    movk x1,#0x4010,lsl #16
    b ioctl
slot:
    mov x0,x20
    mov x1,#0xae46
    movk x1,#0x4020,lsl #16
    add x2,x28,#32
ioctl:
    mov x8,#29
    b call
map:
    mov x0,#0
    mov x2,#3
    mov x3,#1
    mov x5,#0
    mov x8,#222
    b call
unmap:
    mov x8,#215
    b call
close:
    mov x8,#57
call:
    svc #0
    tbnz x0,#63,fail
    ret
log:
    mov x0,#1
    mov x2,#8
    mov x8,#64
    svc #0
    ret
fail:
    sub sp,sp,#32
    stp x0,x1,[sp]
    stp x21,x30,[sp,#16]
    mov x1,sp
    mov x0,#1
    mov x2,#32
    mov x8,#64
    svc #0
    mov x0,#1
exit:
    mov x8,#94
    svc #0
.balign 16
guest:
    mov w5,#0x8000
5:  subs w5,w5,#1
    b.ne 5b
    add w3,w2,#1
    str w3,[x1]
    dsb sy
    str w3,[x0]
    b guest
path: .asciz "/dev/kvm"
initok: .ascii "INIT4OK\n"
ramok: .ascii "RAM64OK\n"
ready: .ascii "REGS_OK\n"
single: .ascii "ONE__OK\n"
multi: .ascii "FOUR_OK\n"
done: .ascii "FREE_OK\n"
