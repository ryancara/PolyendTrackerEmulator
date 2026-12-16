/* Standalone Armv7E-M test for QEMU and Renode. No CE code. */
.syntax unified
.cpu cortex-m7
.fpu fpv5-sp-d16
.thumb
.section .text
.word 0x20001000, reset
.space 12 * 4
.word handler                         /* vector 14, PendSV */
.thumb_func
reset:
    ldr r0, =0xe000ed88
    mov r1, #0xf00000
    str r1, [r0]
    dsb
    isb
    ldr r1, =0x0002ffff
    ldr r2, =0x00030004
    movs r3, #7
    smlad r0, r1, r2, r3
    mov r5, #0x7fffffff
    movs r6, #1
    qadd r4, r5, r6
    vmov.f32 s0, #1.0
    vmov.f32 s1, #2.0
    vmov.f32 s2, #4.0
    vfma.f32 s0, s1, s2
    vsqrt.f32 s3, s0
    mov r8, #0
    ldr r1, =0xe000ed04
    mov r2, #0x10000000
    str r2, [r1]                     /* ICSR.PENDSVSET */
    dsb
    isb
wait_irq:
    cmp r8, #0
    beq wait_irq
    vmov r2, s0
    vmov r3, s3
    mov r1, #0x20000000
    stm r1!, {r0, r2, r3, r4, r8}
    ssat r0, #16, r4
    qadd16 r2, r4, r4
    smulwb r3, r4, r6
    smmulr r5, r4, r4
    vcvta.s32.f32 s4, s3
    vmov r6, s4
    stm r1!, {r0, r2, r3, r5, r6}
done:
    b done
.thumb_func
handler:
    add r8, #1
    bx lr
