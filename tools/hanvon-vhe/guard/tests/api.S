.text
.global _start
_start:
    mov x0, #-100
    adr x1, path
    mov x2, #2
    mov x3, #0
    mov x8, #56  // openat
    svc #0
    tbnz x0, #63, fail
    mov x19, x0
    mov x1, #0xae00  // KVM_GET_API_VERSION
    mov x2, #0
    mov x8, #29
    svc #0
    mov x20, x0
    mov x0, x19
    mov x8, #57  // close
    svc #0
    cbnz x0, fail
    cmp x20, #255
    b.hs fail
    mov x0, x20
    b done
fail:
    mov x0, #255
done:
    mov x8, #93
    svc #0
path: .asciz "/dev/kvm"
