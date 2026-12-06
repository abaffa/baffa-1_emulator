# Baffa-1 with Z80 microcode and RomWBW

A version of the microcode ROMs with which the Baffa-1 executes the Zilog Z80
instruction set. For RomWBW, the microcode makes the board look like a minimal
RC2014: Z2 MMU, 16550 UART and 8-bit CF. RomWBW then runs with no code changes, only
with its own configuration (`RCZ80_baffa1`).

**Requires the U_ESCAPE_1 wire**, which is in the schematic but was not built on the
board. On baffa1emu, use the build with the wire: `make ESCAPE1=1` produces
`build-esc1/baffa1emu`.

## Files

| Path | Contents |
| --- | --- |
| `roms/rom0` … `roms/rom14` | Z80 microcode |
| `roms/rom` | Description of each step and name of each opcode, in the format of the baffa-1_emulator `rom` file (16384×256 bytes of steps + 256×256 bytes of names at 0x400000). Since the table has one name per IR, each name joins the four tables, separated by `; `: main, ED, CB and DD/FD (IX/IY). The vertical bar (`\|`) is not used, because in the microcode editor it separates the FD-escaped instruction |
| `build/boot.rom` | Boot ROM (the board EPROM, `--bios`): loads RomWBW from the disk |
| `build/romwbw.img` | RomWBW CF disk (`hd1k_combo`) with the 512K ROM image in sectors 1024–2047 |
| `romwbw/RCZ80_baffa1.asm` | Platform configuration for RomWBW (`Source/HBIOS/Config`) |
| `romwbw/RCZ80_baffa1.rom` | RomWBW 3.7.0-dev.22 built with this configuration |
| `src/boot.asm` | Boot ROM source |
| `src/testrom.asm` | ROM to run a .COM without a disk (ZEXDOC) |
| `emu_patch/` | baffa1emu patch: IDENTIFY command (ECh) in the IDE |
| `tools/genz80.py` | Z80 microcode generator (uses `uasm.py`) |
| `tools/difftest.py` | Differential test against a reference Z80 emulator |
| `tools/zexsplit.py` | Splits the ZEXDOC table to run in parallel |
| `tools/mkdisk_romwbw.py` | Puts the RomWBW ROM inside the disk image |
| `tools/roteiro.py` | Runs the emulator in a pseudo-terminal and types commands, waiting for the prompts |
| `ref/` | Reference Z80 emulator (z80emu, by Lin Ke-Fong) with the harness used in the tests |
| `logs/` | Output of the tests and of the RomWBW sessions |
| `build.sh` | Rebuilds the ROMs, the boot ROM and the test images |

## How to run

```sh
cd baffa1emu && make ESCAPE1=1
build-esc1/baffa1emu --roms roms --bios build/boot.rom --disk build/romwbw.img
```

```
Baffa-1 - microcodigo Z80 v1.0
Carregando o RomWBW do disco IDE ................................ ok

RomWBW HBIOS v3.7.0-dev.22, 2026-12-03

RCBus [RCZ80_baffa1] Z80 @ 8.000MHz
0 MEM W/S, 1 I/O W/S, Z2 MMU
512KB ROM, 512KB RAM, HEAP=0x5461
ROM VERIFY: 00 00 00 00 PASS

UART0: IO=0x80 16450 MODE=9600,8,N,1
MD0: TYPE=RAM BLOCKS=0x00000200 SIZE=256KB
MD1: TYPE=ROM BLOCKS=0x00000300 SIZE=384KB
IDE: IO=0x10 MODE=RC
IDE0: ATA 8-BIT LBA BLOCKS=0x00018800 SIZE=49MB
...
Boot [H=Help]:
```

At the RomWBW prompt, `C` boots CP/M 2.2 from ROM, `Z` boots ZSDOS and `2.3` boots
CP/M 3 from slice 3 of the CF.

The emulator needs the patch in `emu_patch/`: RomWBW only accepts the disk after it
answers IDENTIFY, as a real CF does, and the baffa1emu IDE model did not have that
command.

## How the microcode implements the Z80

**Dispatch.** U_ESCAPE_1 gives four tables of 256 entries. Each entry has 16 words,
and the longer routines continue in free space found by an allocator.

| Entry | Table | Note |
| --- | --- | --- |
| IR×64+16 | main | the fetch dispatches here; `NOP` (00) falls on the fetch word itself |
| IR×64+32 | ED | `ED 00` falls into the trap, which handles it as a NOP |
| IR×64+48 | CB | `CB 00` (RLC B) sits at 30h, away from the interrupt code |
| IR×64+0 | DD/FD | the prefix filters out `DD 00`/`FD 00`, which would fall into the reset |

**DD/FD.** The prefix copies IX or IY to BP and sets the DIR bit of MSW_L. The roughly
85 affected instructions have variants in this table and write the result back to
SI or DI according to DIR. The others have one word that jumps to the normal
version.

**DDCB/FDCB.** The prefix computes IX+d in TDR and dispatches to the CB table with a
mark in the micro-flags. The (HL) routines of the CB table then use TDR as the
address.

**Registers.**
- A = AL, B = BH, C = BL, D = CH, E = CL, H = DH, L = DL. SP and PC are the Baffa-1's own.
- IX = SI, IY = DI.
- A' = AH. F' = GL, stored already packed.
- BC', DE', HL', I, R and the interrupt mode live in a hidden RAM page. It is frame
  7FFh (the last 2 KB of the 4 MB), reachable only by the microcode, through page
  table 1.

**Flags.**
- Z, C, S and P/V are kept in MSW_H. V comes from the overflow detector of the ALU
  board.
- H (bit 4) and N (bit 1) are kept in GH. H is computed as bit 4 of A ⊕ operand ⊕
  result.
- Parity comes from two 256-byte tables in the hidden page. One of them already
  includes H = 1 for AND and BIT. The microcode reset computes both tables.

**Memory: emulated Z2 MMU.** `OUT (78h–7Bh),A` rewrites the 8 entries of page table 0
that cover that 16 KB window. Bank b takes frames b×8 to b×8+7, so banks 0–31
("ROM") and 32–63 (RAM) sit in the first 1 MB of the 4 MB. Port 7Ch (enable) is
accepted and ignored.

**Reset.** The microcode:
1. builds the page tables;
2. turns paging on;
3. copies the EPROM to banks 60–61;
4. creates the parity tables;
5. starts at 0000h.

The boot ROM then reads the RomWBW image from the CF into banks 0–31, using the 8000h
window. Finally, it executes `OUT (78h),A` at FFFEh: window 0 switches to bank 0 and
the PC continues at 0000h, exactly as after a reset on a board with a Z2.

**I/O ports.** `IN` and `OUT` use only the low 8 bits of the port.

| Ports | Target |
| --- | --- |
| 80h–87h | UART0 16550 (FF80h) |
| 10h–17h | IDE (FFD0h) |
| 78h–7Bh | Z2 MMU (write only) |
| 7Ch–7Fh | ignored |
| others | no device: reads return FFh, writes are ignored |

**Instructions.** All documented instructions are implemented. These undocumented ones
also work: SLL, IXH/IXL/IYH/IYL, `OUT (C),0`, `IN F,(C)`, the copies of NEG, RETN and
IM, and the undefined `ED` opcodes as 2-byte NOPs.

**Block repeats.** LDIR, CPIR, INIR, OTIR and the others move the PC back 2 bytes on
each iteration, like a real Z80. This makes them interruptible.

**Size.** 4,647 of the 16,384 words are used: main table 1,491, ED 1,427, CB 880,
DD/FD 780, and the reset, fetch, trap and DMA take the rest.

## Tests

| Test | Result |
| --- | --- |
| Differential against z80emu | 2,841 runs (every testable instruction × 3 random register sets), 0 differences in registers, documented flags and memory |
| ZEXDOC (all documented flags) | 67 of 67 groups `OK`. It ran in two parallel halves, with 46.6 billion microcycles in total, against 46.7 billion T-states on a real Z80 |
| RomWBW: HBIOS | full boot, ROM verification, MMU, UART, RAM and ROM disks, 49 MB CF |
| RomWBW: CP/M 2.2 from ROM | `DIR` on the ROM disks and on the CF; `SAVE`, `DIR` and `ERA` on the CF; `SURVEY` |
| RomWBW: ZSDOS from ROM | MBASIC with floating point (`2^10`, `SQR(2)`) and loops |
| RomWBW: banked CP/M 3 from the CF | boot with bank switching and `DIR` of the disk |

No test produced a timing warning in the emulator.

On average, the microcode spends 1.0 microcycle per Z80 T-state. At the same clock,
the Baffa-1 runs Z80 programs at the speed of a Z80.

The differential test uses `ref/`: the same images run on the Baffa-1 and on z80emu,
and `difftest.py comparar` checks register by register, ignoring only the X and Y
flags.

## Limitations

- **U_ESCAPE_1 wire:** without it, the ED, CB and DD/FD tables cannot be reached.
- **X and Y flags** (bits 5 and 3 of F) are not computed. ZEXDOC passes, ZEXALL does not.
- **R** does not count on every instruction. `LD A,R` returns the last value written
  and adds 1 on each read.
- **Undocumented DDCB:** the variants that copy the result to a register are not
  implemented, only the (IX+d) forms.
- **Interrupts:** trap 20h services interrupts as IM 1 (RST 38h). The reset clears the
  masks and no instruction writes them, so in practice no device interrupts. That is
  why RomWBW is configured with `INTMODE 0`.
- **Ports:** only the low 8 bits decide the target.
- **Timing:** timing is not cycle-accurate.

## Licenses

The microcode, the boot ROM, the configuration and the tools are distributed under
GPL v2 or later. RomWBW is by Wayne Warthen and contributors (GPL v3). z80emu is by
Lin Ke-Fong ("free, do whatever you want with it"). ZEXDOC is by Frank Cringle (GPL).
