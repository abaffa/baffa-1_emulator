# Baffa-1emu — Baffa-1 emulator

Emulator of the **Baffa-1**, an 8-bit computer with a microprogrammed CPU built from TTL (74LS/74S), derived from the Sol-1. It was written from the 6 sheets of the schematic:

1. Controller
2. ALU
3. Registers
4. Memory/BIOS
5. Interrupts/Clk
6. Panel

Each board is a module, each register corresponds to an IC in the drawing and the signals use the same names. Time advances by clock edges, not by a fixed sequence of functions. A difference in behavior therefore points to a specific IC.

The emulator runs the Sol-1 BIOS, boot loader and kernel up to the `%` prompt, with paging, interrupts and supervisor/user mode.

```
Sol-1 74HC HomebrewCPU MiniComputer
BIOS Version 0.1
...
reading boot sector
executing boot-loader...
loading kernel from disk >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
kernel started
%
```

## Building

Requires C++17 and no external libraries.

**GCC / MinGW / clang**

```sh
make              # build/baffa1emu
make test         # 74181 test + full boot
make disk         # builds sw/data.dsk (boot.obj in sector 0, kernel.obj from sector 1)
make ESCAPE1=1    # build-esc1/baffa1emu, with U_ESCAPE_1 connected (see below)
```

**Visual Studio**

1. Create an empty console project with all the `.cpp` files from `src/`.
2. In **Properties**, for all configurations and platforms:
   - **C/C++ → General → Additional Include Directories:** the project's `include` folder (e.g. `$(ProjectDir)include`).
   - **C/C++ → Language → C++ Language Standard:** ISO C++17.
   - **C/C++ → Preprocessor → Preprocessor Definitions:** `_CRT_SECURE_NO_WARNINGS`.
   - **C/C++ → Precompiled Headers:** Not Using Precompiled Headers.

## Usage

```sh
make disk
./build/baffa1emu --bios sw/bios.obj --disk sw/data.dsk
```

In interactive mode, the keyboard goes to UART0. **Ctrl-]** quits and **Ctrl-R** presses the panel RESET.

| Option | Effect |
| --- | --- |
| `--roms DIR` | directory with `rom0`..`rom14` (default `roms`) |
| `--bios FILE` | BIOS image (default `bios.obj`) |
| `--disk FILE` / `--save-disk` | IDE disk image; written back on exit if it changed |
| `--mkdisk OUT FILE@SECTOR ...` | builds a disk image and exits |
| `--cycles N` | stops after N clock cycles |
| `--until TEXT` | stops when UART0 prints TEXT |
| `--input TEXT` | types TEXT into UART0 (accepts `\n` and `\r`) |
| `--trace-micro` / `--trace-instr` | one line per microcycle / per instruction |
| `--trace-start N` / `--trace-file FILE` | turns tracing on from cycle N / writes it to a file |
| `--random-power-on` / `--seed N` | registers without reset start with garbage, as when the board is powered on |
| `--reset-cycles N` | cycles with RESET held at startup (default 4) |
| `--no-warn` / `--stats` | turns off timing warnings / shows counters on exit |
| `--compat-old` | peripherals identical to the old emulator, to compare traces |

Sample `--trace-micro` line:

```
    12 0011 [00:11] Z=01 D=00z A=0001C1 post-fetch+0 A=19 B=0 op=9A imm=00 W:MARH,PCH
```

The fields are, in order:

- cycle and microaddress;
- `[opcode:step]`;
- ZBUS and DATA_BUS (`z` = undriven);
- physical address;
- the decoded microinstruction, with the registers written after `W:`.

## U_ESCAPE_1

In the drawing, `U_ESCAPE_1` (ROM10 bit 7) feeds bit 5 of the microaddress on post-fetch (`IC_SEQ_03`, pin 11). The next address would then be `IR*64 + U_ESCAPE_1*32 + U_ESCAPE_0*16`. On the assembled board this wire does not exist: it was planned for a future (Z80) microcode. That is why the default is:

```c
// include/baffa1/config.h
#define BAFFA1_ENABLE_U_ESCAPE_1 0
```

With `make ESCAPE1=1` (or `-DBAFFA1_ENABLE_U_ESCAPE_1=1`), the wire takes effect. The current microcode writes ROM10 bit 7 = 1 in the post-fetch words. Because of that, in this build opcode 0x19 is dispatched to 0x660, an empty word, and the machine hangs on the first instruction.

## Architecture

| File | Sheet | Contents |
| --- | --- | --- |
| `src/controller_board.cpp` | 1 | U_ADDRESS, 74LS283 adder, 74S153 mux (offset/branch/fetch/trap/IR), ROM pipeline, IR |
| `src/alu_board.cpp` | 2 | X/Y, Cn, 74S181 ×2, shifter, ZF/OF, U_FLAGS, MSW_H, MSW_L, G, condition mux |
| `src/register_board.cpp` | 3 | 32-source W mux, K, 74LS377 registers, SSP, MAR←PC/ZBUS, MDR←ZBUS/DATA |
| `src/memory_board.cpp` | 4 | page table, 22-bit physical address, BIOS, low RAM, 4 MB, DATA_BUS |
| `src/intclk_board.cpp` | 5 | edge-triggered 74LS74, INT_STATUS_REG, masks, 74LS148, INT_CODE_REG |
| `src/microword.cpp` | 1 | map of the 120 microinstruction bits (IC_RO01..15) |
| `src/machine.cpp` | — | edge scheduler and I/O strobes |
| `src/devices.cpp` | — | peripherals (see below) |
| `include/baffa1/ttl.h` | — | 74181 model |

**Clock cycle**

- **Rising edge of BUF_CLK:** U_ADDRESS, IR, U_FLAGS, MSW_H, MSW_L, G, the 74LS377s, PTB and the interrupt registers sample the nets at the same time. The code reads from a copy of the state and writes into the new one.
- **Rising edge of ~BUF_CLK:** the RD/WR/WE pulses of the current microinstruction end and the pipeline loads `ROM[U_AD]`.

**Microinstruction**

- 15 27512 ROMs with A14/A15 tied to GND (16 K words of 120 bits).
- `*_WRT` signals are active low.
- RD, WR, INT_ACK, CLEAR_ALL_INTS, MDR_OUT_EN and PAGTBL_RAM_WE are active high.

**Memory**

- **Without paging:** address = MAR (16 bits), space `MEMORY_IO = 1`, with the BIOS at 0000–7FFF, low RAM at 8000–FF7F and I/O at FF80–FFFF.
- **With paging:** 2 KB pages. The table has 8 K entries × 16 bits, indexed by MAR_H[7:3] and by PTB (when `FORCE_USER_PTB OR CPU_MODE`). Each entry gives bits A11–A21, MEMORY_IO, PRESENT and WRITEABLE.
- `MEMORY_IO = 0` selects one of the 8 AS6C4008s (4 MB).

## Faithfulness to the drawing

Points where the emulator follows the schematic and the old emulator does not:

| Topic | Behavior |
| --- | --- |
| Reset | Clears the pipeline, U_ADDRESS and MSW_H. With the word cleared, every `*_WRT` is active, so the 74LS377s (including MSW_L, PTB and the masks) load the ZBUS during reset |
| MSW_H bits 12–15 | Receive ZBUS4–7 whenever STATUS_WRT is inactive (IC_FLAGS5 selection) |
| Branch condition | Uses the already-registered U_FLAGS/MSW_H, that is, the values from the previous word |
| ALU Y input | `ALU_B_SRC2 ? K : IMM` (IC_YBUS1/2) |
| PAGE_TABLE_ADDR_SRC | `FORCE_USER_PTB OR CPU_MODE` (IC_OR_1C is a 74LS32) |
| I/O | Decoded by A0–A15 only. The drawing's note about AD16–AD21 is still pending, so I/O appears mirrored |
| IC_CMP2 D6/D7 | Open in the drawing: they read 1 |
| Interrupts | Rising-edge triggered on the 74LS74s; ACK and CLEAR_ALL_INTS clear them asynchronously |
| Undriven DATA_BUS | 0x00 (1 kΩ pull-down) |

Warnings on stderr point out timing risks:

- RD together with MDR_OUT_EN;
- address changing while WR is active;
- page table index changing while WE is active;
- write with a floating DATA_BUS.

The full boot produces no warnings.

## Peripherals: outside the schematic

The 6 sheets do not draw any peripheral. Only the I/O decoding (`IORQ`, `~IO_ADDRESSING`) and the FF80–FFFF range come from them. The models in `src/devices.cpp` are **provisional**: the addresses come from the old emulator and from the BIOS `.equ`s; the behavior is an approximation.

| Address | Model | Note |
| --- | --- | --- |
| FF80 / FF90 | UART 0 / 1 (16550 without FIFO) | One byte per character time; INTR = IER bit 0 and DR; UART0 on INT_REQ_7 |
| FFA0 | RTC (M48T02) | Host time in BCD in registers 9–15 |
| FFB0 | PIO / POST | Registers only |
| FFD0 | 8-bit IDE, LBA | Sector read/write on a raw image |
| FFE0 | Timer | Simplified free-running counters; the actual chip has not been identified |

Selecting the device by A4–A6 is also an assumption. With the schematic of the I/O board, these models can be rebuilt like the other boards.

## Validation

- **74181:** the model matches the gate-by-gate datasheet circuit in all 4,194,304 combinations of two cascaded chips (`tests/test_alu.cpp`).
- **Boot:** BIOS → boot loader → kernel in 2,047,658 cycles, also with `--random-power-on` under several seeds (`tests/boot_test.sh`).
- **Old emulator:** with `--compat-old`, the PC, IR, A, B, C, D, SP and MSW_L traces are identical to those of [baffa-1_emulator](https://github.com/abaffa/baffa-1_emulator) over the 732,019 instructions of the boot. The option matches only two peripheral details: IDE idle = 00 and one extra DRQ byte per sector.

## Software in `sw/`

`bios.obj`, `boot.obj`, `kernel.obj` and `primes.obj` come from [SOL1_MiniComputer](https://github.com/abaffa/SOL1_MiniComputer).

This kernel launches the shell with `push byte %00000100` + `sysret`, which puts the CPU in user mode with MSWL_PAGING_EN = 0. Since `IC_PAGSEL` uses only that bit, the process runs the BIOS at physical address 0, falls into opcode 0x00 and the machine restarts. The old emulator does the same with this image.

## Limitations

- No analog model: gate delays and metastability are not simulated, only flagged by the warnings.
- The panel exists only as a structure of switches (`Panel`), with no graphical interface.
- Provisional peripherals, as described above.

## Related projects

- [baffa-1_emulator](https://github.com/abaffa/baffa-1_emulator) — original emulator.
- [baffa-1_mce](https://github.com/abaffa/baffa-1_mce) — opcode and microcode editor.
- [SOL1_MiniComputer](https://github.com/abaffa/SOL1_MiniComputer) — Sol-1 software.

## License

GPL v2 or later. Copyright (C) 2026 Augusto Baffa.