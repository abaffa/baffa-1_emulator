// Baffa-1 schematic-faithful emulator - Controller Board (folha 1)
//
//  U_ADDRESS (74273 x2, clock BUF_CLK, CLR = RESET)
//      -> U_AD[0..13] -> ROM0..ROM14 (27512, A14/A15 em GND)
//      -> IC_RO01..15 (74273, clock ~BUF_CLK / ~BUF_CLK2, CLR = RESET)
//  Proximo endereco: 74S153 x7 escolhendo entre
//      C0 = U_ADDER (74LS283 x4: U_AD + B, B = +1 ou offset com sinal via 74S257)
//      C1 = IR*64 + U_ESCAPE_1*32 + U_ESCAPE_0*16     (post-fetch)
//      C2 = 0x10                                      (fetch)
//      C3 = 0x20                                      (trap)
//  Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/machine.h"

namespace baffa1 {

void Machine::controller_eval() {
    const Microword& w = s.W;
    const uint8_t typ0 = w.TYP & 1, typ1 = (w.TYP >> 1) & 1;

    // IC_NAND_CONDA (7410): NAND(~FINAL_CONDITION, ~TYP1, TYP0) -> A/B dos 74S257
    // "if type = branch, and condition = false, then next = +1"
    const bool sel_plus_one = typ0 && !typ1 && !n.FINAL_CONDITION;
    uint16_t bterm;
    if (sel_plus_one) {
        bterm = 1;                                   // 1A = VCC, demais A = GND
    } else {
        bterm = w.U_OFFSET & 0x7F;                   // U_OFFSET0..6
        if (w.U_OFFSET & 0x40) bterm |= 0x3F80;      // bits altos = copia de U_OFFSET6
    }
    n.U_ADDER = (uint16_t)((s.U_AD + bterm) & 0x3FFF);

    // IC_AND_CONDA/B/C, IC_OR_CONDB
    const uint8_t mux_b = typ1 & (uint8_t)!typ0;
    const uint8_t mux_a = (uint8_t)(typ1 & (typ0 | ((typ0 ^ 1) & n.ANY_INTERRUPTION)));
    n.MUX = (uint8_t)(mux_b << 1 | mux_a);

    switch (n.MUX) {
    case 0: n.U_ADDRESS_IN = n.U_ADDER; break;
    case 1: {
        uint16_t a = (uint16_t)(s.IR << 6);
        a |= (uint16_t)(w.U_ESCAPE_0 << 4);         // IC_SEQ_03 1C1
#if BAFFA1_ENABLE_U_ESCAPE_1
        a |= (uint16_t)(w.U_ESCAPE_1 << 5);         // IC_SEQ_03 2C1 (fio previsto no desenho)
#endif
        n.U_ADDRESS_IN = a;
        break;
    }
    case 2: n.U_ADDRESS_IN = 0x10; break;            // U_FETCH
    case 3: n.U_ADDRESS_IN = 0x20; break;            // U_TRAP
    }
}

// Subida de BUF_CLK: U_ADDRESS e IR.
void Machine::controller_rise(const State& o) {
    if (reset) s.U_AD = 0;                           // CLR ativo segura o registrador
    else s.U_AD = n.U_ADDRESS_IN;
    if (o.W.IR_WRT == 0) s.IR = n.DATA_BUS;          // REG_IR, G = IR_WRT
}

// Subida de ~BUF_CLK: pipeline <- ROM[U_AD]. Com RESET o 74273 fica limpo (tudo 0).
void Machine::controller_fall() {
    if (reset) {
        for (auto& b : s.W.raw) b = 0;
    } else {
        for (int i = 0; i < BAFFA1_UROM_COUNT; i++) s.W.raw[i] = urom[i][s.U_AD & 0x3FFF];
    }
    s.W.decode();
}

} // namespace baffa1
