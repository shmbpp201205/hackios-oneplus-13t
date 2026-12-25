/* ABL enters with the live FDT in x0. No MMU, watchdog, UFS or EL change
 * before the selected, separately aligned Linux Image entry. */
.section .text.head,"ax"
.global _start
_start:
    b run
    .long 0
    .quad 0, IMAGE_SIZE, 10, 0, 0, 0
    .ascii "ARM\x64"
    .long 0
run:
    mov x19, x0
    mov x20, sp
    adr x9, _start
    add x9, x9, #16, lsl #12
    mov sp, x9
    bl pick
    mov w9, w0
    mov sp, x20
    mov x0, x19
    mov x1, xzr
    mov x2, xzr
    mov x3, xzr
    adr x10, _start
    mov x11, #ANDROID_MIB
    mov x12, #DUET_MIB
    cmp w9, #1
    csel x11, x12, x11, eq
    add x10, x10, x11, lsl #20
    br x10
