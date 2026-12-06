# Baffa-1 — Microcode, original version (v1.0)

Fixes to the microcode ROMs and to the `TASM1.TAB` of the
[baffa-1_emulator](https://github.com/abaffa/baffa-1_emulator) repository. The file
formats do not change, and the files are drop-in replacements for those in `roms/`
and `_web/files/`.

| File | Contents |
| --- | --- |
| `roms/rom0` … `roms/rom14` | Microcode (16 KB each, 256 opcodes × 64 steps) |
| `roms/rom` | Per-step descriptions and opcode names, used by the debugger (16384×256 bytes + 256×256 bytes of names at 0x400000). Each step has the header `[opcode name #cycle]`, the decoding of the microword taken from the fixed ROMs and, as a comment (`; ...`), the original hand-written text, up to the 255-byte limit |
| `roms/rom.txt` | The same description as text, without the 255-byte limit |
| `tools/mkdesc_orig.py`, `tools/mkdesc.py`, `tools/uasm.py` | Generate `rom` and `rom.txt` from the ROMs: `python3 tools/mkdesc_orig.py roms tools/rom_texto_original` |
| `tools/rom_texto_original` | Original hand-written text (the previous `rom`, already adjusted to the fixes), used as the source of the comments |
| `TASM1.TAB` | Table for the TASM assembler |
| `roms/patch.log`, `tasm_patch.log` | List of every change made |

## Microcode changes

1. **Division by zero.** Word AE.50 (AE.51 after the relocation) loaded vector 16h,
   which is `UNDEFINED_OPCODE`. It now loads 14h, which is `TRAP_DIV_ZERO`, as in the
   exception table of the BIOS and the kernel.
2. **Privilege check.** In user mode, the instructions below now raise the privilege
   trap (vector 12h), like `setptb`, `pagemap`, `store` and `load`:
   `stostat` (0D), `sti` (FD 0C), `cli` (FD 0D), `stomsks` (FD 0F),
   `supstop`/paging off (FD 06), `supstart`/paging on (FD 09) and `supcopy` (FD 08).
   Before, `mov al,0` followed by `stostat` put the program in supervisor mode.
3. **Opcodes without microcode.** Before, the CPU hung in an endless loop when
   executing any of them. Now they all raise the undefined-opcode trap (vector 16h).
   There are 88 opcodes with the `FD` prefix, including `FD C3`, which was half
   written, plus `B8`.
4. **`FD xx` landing in the middle of another routine.** In 01–05, 4B, 4C and AE, the
   normal code ran past step 16 and took over the entry point of the prefixed
   instruction. The code was shifted by one position and step 16 was freed. `FD 01`
   and `FD 05` now raise the undefined-opcode trap. `FD 02`, `03`, `04`, `4B`, `4C`
   and `AE` became NOPs, because the space left in those instructions cannot hold the
   trap, which takes 29 words.
5. **Cleanup.** 52 words that no path reached were erased. In 28 of them, ROM10 and
   ROM11 were 00, which would write PC, SP, BP and MAR at the same time if they were
   ever executed.

Every new word was copied from existing microcode. The trap is the same as in
`setptb` (01.02–01.30), with only the vector changed, and the mode check is the same
as in 01.00. Steps 0–15 of each instruction remain reserved for the normal code, and
the `FD` entries remain at step 16.

## TASM1.TAB changes

- Fixed `MOV G,DI`: it generated `FD 7D` (`dec b`); it now generates `FD 7E`.
- Fixed `LEA D,[BP+A*2^+@+B]`: it generated `FD F9` (the u16 form); it now generates `FD F8`.
- Removed `MOV B,[BP+D]`: it generated 2D, which is `mov b,d`. This instruction does not exist in the microcode.
- Removed `MOV WORD[@],@` (B8), which has no microcode.
- Added 27 instructions that already had microcode but no entry in the table:
  `MOV [D],BL`, `MOV [D+@],BL`, `MOV [SP+@],AL/A`, `MOV [SP+D],AL/A`,
  `SUB A,C/D`, `SUB B,A/C/D`, `SUB C,A/B/D`, `SUB D,C`,
  `ADD AL,AH/BH/CL/CH/DL/DH`, `ADD BL,AH`, `ADD CL,AL/AH`,
  `CMP BYTE[SP+@],@`, `CMP WORD[SP+@],@` and `SUPSTOP` (FD 06, which turns paging off and jumps to A).
  They were placed before the `@` entries of the same mnemonic, so that TASM does not
  confuse them with the immediate-operand form.

## Verification

- The flow of each of the 415 old entry points was compared with that of the new
  version. They are all identical, word for word, with three exceptions: the
  division-by-zero vector, the added privilege check and the shifted branches.
- None of the 512 entries (256 opcodes, with and without `FD`) lands on an empty word
  anymore. No unreachable word is left.
- Only paths that write the status, the PTB, the page table or the interrupt masks
  now go through a mode check. The exceptions are the trap entries and `sysret`,
  which restores the status with an OR and therefore cannot clear MODE.
- `bios.asm` (506 instructions) and `kernel.asm` (1,913 instructions) produce exactly
  the same bytes with the old table and with the new one.

### Tests on baffa1emu

- **Boot:** BIOS → boot loader → kernel up to the `%` prompt. The test passed in four
  ways: normal, with `--random-power-on` (seeds 1 and 99) and with `--compat-old`.
  The kernel reaches `kernel started` in 2,047,695 cycles, against 2,047,658 with the
  old ROMs. The difference comes from the mode check in `stostat` and `cli`.
- **Instruction trace:** over 30 million boot cycles, PC, IR and every register were
  identical to those of the old ROMs, instruction by instruction.
- **`tests/test_correcoes.asm`**, assembled with the new TASM1.TAB and run as the BIOS:

| Test | Old ROMs | New ROMs |
| --- | --- | --- |
| `div a,b` with B = 0 | undefined-opcode handler | `TRAP_DIV_ZERO` |
| `FD C4` (no microcode) | CPU hangs | undefined-opcode trap |
| `FD 01` / `FD 02` / `B8` | — | undefined trap / NOP / undefined trap |
| `sub a,c`, `mov g,di`, `add al,ah`, `mov [sp+i16],al` / `mov al,[sp+i16]` | — | correct results (6, 31h, 33h, 'k') |
| `cli`, `sti`, `stostat` in user mode | they execute; `stostat` switches to supervisor | three privilege traps; stays in user mode |

Output with the new ROMs: `[Z1U2U34U5613k]uPPP4E`.

`tests/asm.py` is a minimal assembler based on TASM1.TAB, written only for this test:
`python3 asm.py test_correcoes.asm ../TASM1.TAB teste.obj` and then
`baffa1emu --roms ../roms --bios teste.obj --until E`.

## Behavior that did not change

- The privilege and division traps save only the MODE bit of the status. Because of
  that, `sysret` returns to the program with interrupts off, unless the handler turns
  them back on.
- `rep movsb/stosb/cmpsb`, `mul`, `div` and `supcopy` loop inside the microcode. No
  interrupt is serviced while they run.
- U_ESCAPE_1 and ESC_IN_SRC remain at 1, as before. The new words follow the same
  pattern.
