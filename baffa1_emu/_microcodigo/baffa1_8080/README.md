# Baffa-1 with 8080 microcode and CP/M 2.2

A version of the microcode ROMs with which the Baffa-1 executes the Intel 8080
instruction set. It comes with a boot ROM and a CP/M 2.2 BIOS for the IDE disk.
Everything was tested on baffa1emu.

## Files

| Path | Contents |
| --- | --- |
| `roms/rom0` … `roms/rom14` | 8080 microcode (replace the Baffa-1 ROMs) |
| `roms/rom` | Description of each step and name of each opcode, in the format of the baffa-1_emulator `rom` file (16384×256 bytes of steps + 256×256 bytes of names at 0x400000) |
| `roms/opcodes.txt` | The 256 opcodes and the size of each routine in microwords |
| `build/boot.rom` | Boot ROM (the memory board EPROM, `--bios`) |
| `build/cpm.dsk` | 4 MB IDE disk: CP/M on track 0, test files on A: |
| `build/TST8080.rom` … `8080EXM.rom` | CPU tests ready for `--bios`, no disk needed |
| `disk/` | Files that `build.sh` puts on A: |
| `logs/` | Test output and a CP/M session |
| `src/bios.asm` | CP/M 2.2 BIOS (CBIOS) |
| `src/boot.asm` | Boot ROM: reads track 0 from the IDE disk and jumps to the BIOS |
| `src/testrom.asm` | ROM to run a .COM without a disk (minimal BDOS, functions 2 and 9) |
| `cpm22/` | CP/M 2.2 CCP and BDOS (DRI source, Eric Smith's format) and binaries assembled at D400h/DC00h |
| `tools/uasm.py` | Micro-assembler: builds the 120-bit words from named fields |
| `tools/gen8080.py` | Generates the 8080 microcode |
| `tools/asm8080.py` | 8080 assembler (accepts the syntax of the DRI sources) |
| `tools/mkdisk.py` | Creates the disk image; also lists and extracts files |
| `tools/session.py` | Runs the emulator in a pseudo-terminal and types commands at the `A>` prompt |
| `build.sh` | Rebuilds everything: ROMs, boot, CCP/BDOS, BIOS and disk |

## How to run

```sh
baffa1emu --roms roms --bios build/boot.rom --disk build/cpm.dsk
```

```
Baffa-1 - microcodigo 8080 v1.0
Carregando CP/M da trilha 0 do IDE ................ ok

Baffa-1 (microcodigo 8080) - CP/M 2.2, 60K
BIOS 1.0 - disco A: IDE 4 MB

A>DIR
A: LEIAME   TXT : TST8080  COM : 8080PRE  COM : CPUTEST  COM
A: 8080EXM  COM
```

Use `--save-disk` to keep in the file whatever is written to the disk.

## How the microcode implements the 8080

**Registers.** A = AL, B = BH, C = BL, D = CH, E = CL, H = DH, L = DL. SP and PC are
the Baffa-1's own. MDR, TDR, GH and the MAR are used as temporaries.

**Flags.**
- Z, CY and S are kept in MSW_H.
- AC is kept in the OF bit of MSW_H. It is computed as bit 4 of A ⊕ operand ⊕ result.
  For ANA, it follows the 8080 rule: bit 3 of (A | operand).
- P is computed only when something needs it. Every operation that changes P stores
  the result in GL, at no extra cost because it uses the same ZBUS. The parity of GL
  is only computed in `PUSH PSW` and in the `JPE`/`JPO`/`CPE`/`CPO`/`RPE`/`RPO`
  branches. `POP PSW` writes to GL a byte with the correct parity.

**Dispatch.** The fetch takes two words and dispatches each opcode to IR×64+16, with
U_ESCAPE_0 = 1. As a result:
- `NOP` (00h) falls on the fetch word itself;
- steps 0–15 of block 0 are left free for the reset;
- each routine can take up to 64 words, from IR×64+16 to IR×64+79.

**Memory.** The microcode reset:
- builds page table 0, with all 32 pages pointing to RAM, and table 1, an identity
  map of the I/O space (EPROM, low RAM and devices);
- turns paging on;
- copies the EPROM (0000h–7FFFh) to RAM and starts executing at 0000h.

This gives the 8080 program the full 64 KB of RAM.

**I/O.** `IN p` and `OUT p` access FF80h + (p & 7Fh) through table 1, using
FORCE_USER_PTB. This gives these ports:

| Ports | Device |
| --- | --- |
| 00h–0Fh | UART0 16550 (data 00h, LSR 05h) |
| 10h–1Fh | UART1 |
| 20h–2Fh | RTC M48T02 |
| 30h–3Fh | PIO 0 |
| 50h–5Fh | IDE (data 50h, LBA 53h–56h, command/status 57h) |
| 60h–6Fh | 8253 timer |

Ports 80h–FFh mirror 00h–7Fh.

**Undocumented opcodes.** They work as on the 8080: 08/10/…/38 = NOP, CB = JMP,
D9 = RET, DD/ED/FD = CALL.

**U_ESCAPE_1.** It is 0 in every word, so the ROMs work with and without the wire
(`make ESCAPE1=1`).

**Size.** 1,283 of the 16,384 words are used. The largest routine (`CPO`) has 27 words.

## CP/M 2.2 BIOS

- **Memory:** 60 KB system, with the CCP at D400h, the BDOS at DC00h and the BIOS at EA00h.
- **Console:** UART0.
- **Disk A::** IDE in LBA mode, with 128-byte records and 64 per track (8 KB = 16
  sectors of 512 bytes). There are 512 tracks (4 MB), 2 KB blocks, 512 directory
  entries and one system track. A write reads the sector, replaces the 128 bytes and
  writes it back.
- **Track 0:** LBA 0–10 hold the CCP and BDOS, reloaded on warm boot. LBA 11–15
  hold the BIOS.
- **Boot ROM:** initializes the UART (9600 8N1), reads LBA 0–15 to D400h and jumps
  to EA00h.

## Tests on baffa1emu

| Test | Result |
| --- | --- |
| TST8080 (Microcosm) | `CPU IS OPERATIONAL` |
| 8080PRE | `8080 Preliminary tests complete` |
| CPUTEST (SuperSoft Diagnostics II) | `CPU TESTS OK`. It took 221.8 million microcycles; a real 8080 takes 255.7 million T-states |
| 8080EXM (full exerciser, all flags, including AC and P) | 25 of 25 groups with `PASS` and the CRC of a real 8080. It took 2.92 billion instructions in 23.1 billion microcycles; the 8080 takes 23.8 billion T-states |
| CP/M 2.2 | boot; `DIR`, `TYPE`, `SAVE`, `REN`, `ERA`; running TST8080, 8080PRE and CPUTEST from the disk, with a warm boot on return |
| Emulator with `ESCAPE1=1` | TST8080 passes |

No test produced a timing warning in the emulator. The full logs are in `logs/`.

The first complete run of 8080EXM used an earlier version of the ROMs. In it, `IN`
changed the MAR during the I/O read strobe, so a device read never finished. The
exerciser does not use `IN`, and the rest of the microcode is identical. The 22
groups from `<daa,cma,stc,cmc>` onward were rerun with the final ROMs and also
passed (`logs/8080EXM_parte2.txt`).

On average, the microcode spends 0.97 microcycle per 8080 T-state. At the same
clock, the Baffa-1 runs 8080 programs at roughly the speed of an 8080.

To repeat the CP/M test:

```sh
python3 tools/session.py baffa1emu roms build/boot.rom build/cpm.dsk "DIR" "TST8080" "SAVE 8 T.COM" "DIR"
```

## Limitations

- **Interrupts:** trap 20h is implemented as `RST 7`, that is, it pushes the PC and
  jumps to 0038h. However, the reset clears the masks, and no 8080 instruction writes
  that register. In practice no device interrupts. `EI` and `DI` only change the
  interrupt bit of the status register.
- **`HLT`** waits for an interrupt. With interrupts off, it stays halted forever, as
  on the 8080.
- **Ports:** the 8080's 256 ports map onto the 128 I/O addresses.
- **Timing:** timing is not cycle-accurate, although the total is close to the
  8080's (see the tests).
- **CCP and BDOS:** they were assembled without the serial number check.

## Licenses

The microcode, the BIOS, the boot ROM and the tools are distributed under GPL v2 or
later. CCP and BDOS: © Digital Research, distributed with the 2022 permission of
DRDOS, Inc. (see `cpm22/LICENSE.txt`). The 8080 test programs come from
<https://github.com/superzazu/8080>.
