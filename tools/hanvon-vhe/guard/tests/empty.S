.text
.global _start
_start:
    sub sp, sp, #32
    str xzr, [sp, #8]
    stp xzr, xzr, [sp, #16]
    mov x0, #-100
    adr x1, path
    mov x2, #2
    mov x3, #0
    mov x8, #56
    svc #0
    str x0, [sp]
    mov x19, x0
    mov x20, #1
    tbnz x0, #63, report
    mov x1, #0xae01
    mov x2, #0
    mov x8, #29
    svc #0
    str x0, [sp, #8]
    mov x20, #2
    tbnz x0, #63, close_kvm
    mov x8, #57
    svc #0
    str x0, [sp, #16]
    cmp x0, #0
    cset x20, ne
    lsl x20, x20, #2
close_kvm:
    mov x0, x19
    mov x8, #57
    svc #0
    str x0, [sp, #24]
    cbz x0, report
    orr x20, x20, #8
report:
    mov x0, #1
    mov x1, sp
    mov x2, #32
    mov x8, #64
    svc #0
    mov x0, x20
    mov x8, #93
    svc #0
path: .asciz "/dev/kvm"
