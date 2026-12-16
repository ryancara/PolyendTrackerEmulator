"""Synthetic Cortex-M7 smoke test and warm-loop throughput, independent of CE."""
import statistics
import time

from probe import arm, cpu

# smlad r0,r1,r2,r3; qadd r4,r5,r6; vfma.f32 s0,s1,s2; vsqrt.f32 s3,s0
# subs r7,#1; bne back to the first instruction
CODE = bytes.fromhex("21fb0230 86fa85f4 a0ee810a f1eec01a 013f f5d1")
BASE = 0x60030000


def main():
    m = cpu()
    m.mem_map(BASE, 4096)
    m.mem_write(BASE, CODE)
    m.reg_write(arm.UC_ARM_REG_C1_C0_2, 0xf << 20)
    m.reg_write(arm.UC_ARM_REG_FPEXC, 1 << 30)
    for reg, value in [(arm.UC_ARM_REG_R1, 0x0002ffff), (arm.UC_ARM_REG_R2, 0x00030004),
                       (arm.UC_ARM_REG_R3, 7), (arm.UC_ARM_REG_R5, 0x7fffffff),
                       (arm.UC_ARM_REG_R6, 1), (arm.UC_ARM_REG_S1, 0x40000000),
                       (arm.UC_ARM_REG_S2, 0x40800000)]:
        m.reg_write(reg, value)
    samples = []
    count = 1_000_000
    for n in [1] + [count] * 9:
        m.reg_write(arm.UC_ARM_REG_R7, n)
        m.reg_write(arm.UC_ARM_REG_S0, 0x3f800000)
        start = time.perf_counter()
        m.emu_start(BASE | 1, BASE + len(CODE))
        elapsed = time.perf_counter() - start
        # Repeatedly add 2 * 4 to 1. Both expected results are exact in f32.
        result = 0x41100000 if n == 1 else 0x4af42402
        for reg, expected in [(arm.UC_ARM_REG_R0, 9), (arm.UC_ARM_REG_R4, 0x7fffffff),
                              (arm.UC_ARM_REG_R7, 0), (arm.UC_ARM_REG_S0, result)]:
            if m.reg_read(reg) != expected:
                raise RuntimeError(f"register {reg} mismatch: {m.reg_read(reg):#x}")
        if n == 1:
            if m.reg_read(arm.UC_ARM_REG_S3) != 0x40400000:
                raise RuntimeError("sqrt(9) mismatch")
            print("SMLAD QADD VFMA.F32 VSQRT.F32 OK")
        else:
            samples.append(elapsed * 1000)
    median = statistics.median(samples)
    print("6M guest instructions per run, ms:", " ".join(f"{x:.2f}" for x in samples))
    print(f"median {median:.2f} ms, {6000 / median:.1f} synthetic MIPS")


if __name__ == "__main__":
    main()
