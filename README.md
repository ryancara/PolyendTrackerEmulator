# Tracker+ CE firmware feasibility probe

**Investigation for architecture review.** Three official releases execute the same initial Thumb instructions without patches. All three immediately need the i.MX RT1051 FlexRAM configuration registers. See the [feasibility report](FEASIBILITY.md) for the recommendation, hardware gaps and decision gates. This is a headless reset probe. It does not boot the application or play audio.

## Reproduce the entry trace

Run in this directory with Python 3.12 and trusted Tracker+ CE releases. Tested on Debian 13 x86-64. No hardware, guest rebuild, SD image or bootloader dump is needed. Use an isolated environment for binary guests. The parser checks structure, not provenance or product identity.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
for v in 1.0.0 1.1.0 1.1.1; do
  f="TrackerPlus_CE_$v.ptf"
  curl -fLSs "https://github.com/polyend/tracker-ce/releases/download/v$v/$f" -o "$f" || exit 1
done
shasum -a 256 -c releases.sha256 || exit 1
python probe.py TrackerPlus_CE_*.ptf > strict.txt
diff -u evidence/strict.txt strict.txt
python probe.py --stub-gpr TrackerPlus_CE_*.ptf > gpr.txt
diff -u evidence/gpr.txt gpr.txt
python cpu_check.py
```

Linux can use `sha256sum -c releases.sha256`. Digests are from the [release API](https://api.github.com/repos/polyend/tracker-ce/releases). For another trusted release use `python probe.py path/to/image.ptf`. The manifest pins the regression corpus only. No release names or symbol addresses enter execution.

An unmapped access ends the probe normally and prints STOP. **Compare the trace** to check which access occurred. Bad input, other CPU errors and exhausting the 128-instruction budget are errors. The default run maps no devices. The optional stub stores two 32-bit words initialized to zero. It neither reconfigures memory nor implements register side effects. The CPU benchmark executes only a synthetic loop and enables FP directly in the engine.

## Independent system checks

Optional tools on PATH were Renode 1.17.1 Linux portable, GNU Arm binutils 2.44 and QEMU system ARM 10.0.13. From the same directory, with the venv active, run the following. Generated binaries stay local.

```sh
python -c 'from probe import load, Path; Path("ce.bin").write_bytes(load(Path("TrackerPlus_CE_1.1.1.ptf").read_bytes())[0])'
renode --disable-xwt --console --plain entry.resc

arm-none-eabi-as check.S -o check.o
arm-none-eabi-ld -Ttext=0 -e 0 check.o -o check.elf
arm-none-eabi-objcopy -O binary check.elf check.bin
renode --disable-xwt --console --plain check.resc
( sleep 1; echo 'xp /10wx 0x20000000'; echo quit ) | qemu-system-arm -M mps2-an500 -kernel check.bin -display none -serial none -monitor stdio
```

`entry.resc` loads the exact decoded image bytes and steps 20 instructions. Renode warns and continues through missing devices. `m7.repl` supplies RAM, writable flash backing and an M7 with NVIC. The fixed 528 MHz SysTick setting is a placeholder. The second experiment uses an independent test program at zero on both systems. No Tracker firmware runs on the QEMU test board.

Compare [captured output](evidence/system.txt) ignoring timestamps and case. Renode prints the step PC before the ten words. The words starting at 0x20000000 should be

```text
00000009 41100000 40400000 7fffffff 00000001
00007fff 7ffffffe 00007fff 3fffffff 00000003
```

These represent SMLAD, VFMA.F32, VSQRT.F32, QADD, one PendSV handler visit followed by return, SSAT, QADD16, SMULWB, SMMULR and VCVTA.S32.F32. The program spins after storing results. On a slow host use the monitor interactively and repeat the memory read. A successful process exit alone proves nothing.
