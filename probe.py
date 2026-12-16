"""Bounded Tracker+ application entry probe. No boot ROM or interrupt model."""
import argparse
import hashlib
from pathlib import Path
import struct

import capstone as cs
import unicorn as uc
from unicorn import arm_const as arm

FLASH = 0x60030000
LIMIT = 0x61000000
GPR = 0x400AC000


def load(raw):
    """Accept only the contiguous objcopy Intel HEX profile used by CE releases."""
    data = bytearray()
    base = start = None
    done = False
    for n, line in enumerate(raw.splitlines(), 1):
        if done or not line.startswith(b":"):
            raise ValueError(f"unexpected line {n}")
        b = bytes.fromhex(line[1:].decode("ascii"))
        if len(b) < 5 or len(b) != b[0] + 5 or sum(b) % 256:
            raise ValueError(f"bad record length or checksum at {n}")
        size, offset, kind = struct.unpack_from(">BHB", b)
        payload = b[4:-1]
        if kind == 0 and base is not None and size:
            if (base + offset != FLASH + len(data) or offset + size > 65536
                    or base + offset + size > LIMIT):
                raise ValueError(f"unexpected address at {n}")
            data.extend(payload)
        elif kind == 4 and not offset and size == 2:
            base = int.from_bytes(payload, "big") << 16
        elif kind == 5 and not offset and size == 4 and start is None:
            start = int.from_bytes(payload, "big")
        elif kind == 1 and not offset and not size:
            done = True
        else:
            raise ValueError(f"unsupported record at {n}")
    if not done or len(data) < 8:
        raise ValueError("incomplete image")
    sp, pc = struct.unpack_from("<II", data)
    if not (0x20000000 < sp <= 0x20058000 and sp % 8 == 0 and pc & 1
            and FLASH <= pc < FLASH + len(data) and start in (None, pc)):
        raise ValueError("invalid Tracker+ vectors or entry mismatch")
    return bytes(data), sp, pc


def cpu():
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.ctl_set_cpu_model(arm.UC_CPU_ARM_CORTEX_M7)
    return m


def run(raw, stub=False):
    data, sp, pc = load(raw)
    print(f"sha256={hashlib.sha256(raw).hexdigest()} bytes={len(data)} "
          f"msp={sp:#010x} entry={pc:#010x} stub={stub}")
    m = cpu()
    m.mem_map(FLASH, LIMIT - FLASH, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(FLASH, data)
    for addr, size in [(0, 0x20000), (0x20000000, 0x58000),
                       (0x20200000, 0x8000), (0x80000000, 0x4000000)]:
        m.mem_map(addr, size)
    m.reg_write(arm.UC_ARM_REG_XPSR, 1 << 24)
    m.reg_write(arm.UC_ARM_REG_MSP, sp)
    if stub:
        regs = {0x40: 0, 0x44: 0}

        def read(machine, offset, width, user):
            if offset not in regs or width != 4:
                raise ValueError("unsupported GPR read")
            return regs[offset]

        def write(machine, offset, width, value, user):
            if offset not in regs or width != 4:
                raise ValueError("unsupported GPR write")
            print(f"stub GPR+{offset:#x} <- {value:#010x}")
            regs[offset] = value

        m.mmio_map(GPR, 4096, read, None, write, None)

    decoder = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
    fault = []

    def trace(machine, addr, size, user):
        ins = next(decoder.disasm(machine.mem_read(addr, size), addr))
        print(f"{addr:08x} {ins.mnemonic} {ins.op_str}")

    def stop(machine, access, addr, width, value, user):
        op = {uc.UC_MEM_READ_UNMAPPED: "read", uc.UC_MEM_WRITE_UNMAPPED: "write",
              uc.UC_MEM_FETCH_UNMAPPED: "fetch"}[access]
        here = machine.reg_read(arm.UC_ARM_REG_PC)
        detail = f" value={value:#010x}" if op == "write" else ""
        print(f"STOP pc={here:#010x} {op}{width * 8} {addr:#010x}{detail}")
        fault.append((op, addr, width))
        return False

    m.hook_add(uc.UC_HOOK_CODE, trace)
    m.hook_add(uc.UC_HOOK_MEM_UNMAPPED, stop)
    try:
        m.emu_start(pc, LIMIT, count=128)
    except uc.UcError as exc:
        if fault and exc.errno in (uc.UC_ERR_READ_UNMAPPED, uc.UC_ERR_WRITE_UNMAPPED,
                                   uc.UC_ERR_FETCH_UNMAPPED):
            return fault[0]
        raise
    raise RuntimeError("execution ended without an unmapped access")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--stub-gpr", action="store_true")
    args = parser.parse_args()
    for image in args.images:
        run(image.read_bytes(), args.stub_gpr)
