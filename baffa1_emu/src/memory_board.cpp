// Baffa-1 schematic-faithful emulator - Memory/BIOS Board (folha 4)
//
//  Paginacao: tabela 2x CY62256 (8K entradas x 16 bits), endereco =
//      A0..A4  = MAR_H_3..7 (pagina de 2 KB dentro de 64 KB)
//      A5..A12 = PTB se PAGE_TABLE_ADDR_SRC, senao 0     (PAGTBL_ADDR_L/H, 74LS157)
//      PAGE_TABLE_ADDR_SRC = FORCE_USER_PTB OR MSWL_CPU_MODE   (IC_OR_1C, 74LS32)
//  Entrada: L = A11..A18, H bits 0..2 = A19..A21, bit 3 = MEMORY_IO, bit 4 = PRESENT, bit 5 = WRITEABLE
//  Com MDR_TO_PAGTBL_EN a RAM tem OE desligado e o MDR dirige DQ (IC_MDR_BUF_*).
//  Paginacao desligada: A11..A15 = MAR_H_3..7, A16..A21 = 0, MEMORY_IO = 1.
//
//  Espaco MEMORY_IO = 1 (decodificado so por A0..A15, como no desenho):
//      0000-7FFF BIOS (27512, A15 em GND)
//      8000-FF7F LOW_MEM (CY62256)
//      FF80-FFFF I/O, dispositivo = A4..A6 (74LS138)
//  A nota do desenho ("UART so se AD21..AD16 = 0") continua pendente, entao o
//  I/O e a RAM baixa aparecem espelhados em toda pagina com MEMORY_IO = 1.
//  Espaco MEMORY_IO = 0: 8x AS6C4008, chip = A19..A21 (IC_MEM_SEL 74LS138).
//
//  Strobes: RD/WR saem do pipeline sem qualificacao de fase de clock (IC_RDWR1B).
//  O emulador escreve no fim do pulso (subida de ~BUF_CLK) e avisa quando o
//  endereco muda com WE ativo.
//  Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/machine.h"

namespace baffa1 {

static inline uint8_t bit(uint8_t v, int n) { return (v >> n) & 1; }

void Machine::memory_eval() {
    const Microword& w = s.W;

    n.BUS_TRISTATE = bit(s.MSWL, MSWL_DMA_ACK) | bit(s.MSWL, MSWL_HALT);  // IC_OR_1D

    // --- Tabela de paginas
    const uint8_t pt_src = w.FORCE_USER_PTB | bit(s.MSWL, MSWL_CPU_MODE);
    n.PT_INDEX = (uint16_t)(((s.MARH >> 3) & 0x1F) | (pt_src ? (s.PTB << 5) : 0));
    if (w.MDR_TO_PAGTBL_EN) n.PT_DATA = (uint16_t)(s.MDRL | (s.MDRH << 8));
    else n.PT_DATA = (uint16_t)(pt_l[n.PT_INDEX] | (pt_h[n.PT_INDEX] << 8));

    // --- Endereco fisico
    uint32_t addr;
    if (bit(s.MSWL, MSWL_PAGING_EN)) {
        const uint8_t h = (uint8_t)(n.PT_DATA >> 8);
        addr = (uint32_t)(s.MARL | ((s.MARH & 7) << 8));
        addr |= (uint32_t)((n.PT_DATA & 0x7FF) << 11);
        n.MEMORY_IO = bit(h, 3);
        n.PAGE_PRESENT = bit(h, 4);
        n.PAGE_WRITEABLE = bit(h, 5);
    } else {
        addr = s.mar();
        n.MEMORY_IO = 1;
        n.PAGE_PRESENT = 1;
        n.PAGE_WRITEABLE = 1;
    }

    // --- Barramento: CPU ou painel (IC_RDWR1A/1B, IC_ADDR_OUT*)
    if (n.BUS_TRISTATE) {
        n.ADDRESS = panel.address & 0x3FFFFF;
        n.BUS_RD = panel.rd;
        n.BUS_WR = panel.wr;
        n.BUS_MEM_IO = panel.mem_io;
    } else {
        n.ADDRESS = addr & 0x3FFFFF;
        n.BUS_RD = w.RD;
        n.BUS_WR = w.WR;
        n.BUS_MEM_IO = n.MEMORY_IO;
    }

    // --- Decodificacao de I/O
    const uint16_t a16 = (uint16_t)(n.ADDRESS & 0xFFFF);
    n.IO_SEL = (n.BUS_MEM_IO && (a16 & 0xFF80) == 0xFF80) ? (int)((a16 >> 4) & 7) : -1;

    // --- DATA_BUS: quem dirige?
    int drivers = 0;
    uint8_t v = 0xFF;
    if (n.BUS_RD) { v &= memory_read(n.ADDRESS, n.IO_SEL, n.BUS_MEM_IO); drivers++; }
    if (w.MDR_OUT_EN) { v &= w.MDR_OUT_SRC ? s.MDRH : s.MDRL; drivers++; }   // IC_MDR_OUT_L/H
    if (n.BUS_TRISTATE && panel.wr) { v &= panel.data; drivers++; }
    n.DATA_DRIVEN = drivers > 0;
    n.DATA_BUS = drivers ? v : 0x00;                    // R_DATA_0..7 = pull-down 1K
}

uint8_t Machine::memory_read(uint32_t addr, int io_sel, bool mem_io) {
    if (mem_io) {
        if (io_sel >= 0) return dev.read(io_sel, addr, false);
        const uint16_t a = (uint16_t)(addr & 0xFFFF);
        if (a & 0x8000) return lowmem[a & 0x7FFF];
        return bios[a & 0x7FFF];
    }
    const uint32_t chip = (addr >> 19) & 7;
    return highmem[chip * BAFFA1_HIGHMEM_CHIP + (addr & 0x7FFFF)];
}

// Subida de ~BUF_CLK: fim do pulso de WE / RD da micro-instrucao que termina.
void Machine::memory_fall() {
    const Microword& w = s.W;
    if (n.BUS_WR) {
        if (n.BUS_RD) warn("RD e WR ativos juntos em %06X", n.ADDRESS);
        const uint8_t d = n.DATA_BUS;
        if (!n.DATA_DRIVEN) warn("escrita em %06X com DATA_BUS sem driver (pull-down = 00)", n.ADDRESS);
        if (n.BUS_MEM_IO) {
            const uint16_t a = (uint16_t)(n.ADDRESS & 0xFFFF);
            if (n.IO_SEL < 0) {
                if (a & 0x8000) lowmem[a & 0x7FFF] = d;
                // BIOS: EPROM, escrita ignorada
            }
        } else {
            const uint32_t chip = (n.ADDRESS >> 19) & 7;
            highmem[chip * BAFFA1_HIGHMEM_CHIP + (n.ADDRESS & 0x7FFFF)] = d;
        }
    }
    // Tabela de paginas: WE = ~PAGTBL_RAM_WE (IC_NOT2D)
    if (w.PAGTBL_RAM_WE) {
        if (!w.MDR_TO_PAGTBL_EN) warn("PAGTBL_RAM_WE sem MDR_TO_PAGTBL_EN: DQ sem driver em %04X", n.PT_INDEX);
        pt_l[n.PT_INDEX] = (uint8_t)(n.PT_DATA & 0xFF);
        pt_h[n.PT_INDEX] = (uint8_t)(n.PT_DATA >> 8);
    }
}

} // namespace baffa1
