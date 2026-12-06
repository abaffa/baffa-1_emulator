// Baffa-1 schematic-faithful emulator - ALU Board (folha 2)
//
//  X = ALU_A_SRC5 ? mux(MSW_H, MSW_L, G_L, G_H) : W      (74LS153 x4 + 74LS157 x2)
//  Y = ALU_B_SRC2 ? K : IMM                              (74LS157 x2)
//  ALU = 74S181 x2 em cascata, Cn vindo de IC_ALU_CF (74S153) xor ALU_CF_IN_INV
//  ZBUS = shift/bypass (74LS153 x4 + 74LS151) -> 74LS244 (sempre habilitado)
//  U_FLAGS (74273), REG_FLAGS/MSW_H (74273), REG_STATUS/MSW_L (74LS377), G (74LS377)
//  Condicao: IC_U_CODE_FLAGS (74LS157) -> IC_CMP1/IC_CMP2 (74LS151) -> IC_ALU_COND -> XOR COND_INV
//  Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/machine.h"
#include "baffa1/ttl.h"

namespace baffa1 {

static inline uint8_t bit(uint8_t v, int n) { return (v >> n) & 1; }

void Machine::alu_eval() {
    const Microword& w = s.W;

    // --- X: IC_CARRY_IN1..4 ("CARRY IN MUX" no desenho, na verdade o mux de W) + IC_XBUS1/2
    uint8_t wmux2;
    switch (w.ALU_A_SRC & 3) {
    case 0: wmux2 = s.MSWH; break;
    case 1: wmux2 = s.MSWL; break;
    case 2: wmux2 = s.GL; break;
    default: wmux2 = s.GH; break;
    }
    n.X = (w.ALU_A_SRC & 0x20) ? wmux2 : n.W;

    // --- Y: IC_YBUS1/2, A/B = ALU_B_SRC_2 (A = IMM, B = K)
    n.Y = (w.ALU_B_SRC & 4) ? n.K : w.IMM;

    // --- Cn: IC_ALU_CF 1C0 = VCC, 1C1 = MSWH_CF, 1C2 = U_CF, 1C3 = GND; IC_XOR_1D
    uint8_t cf_src;
    switch (w.ALU_CF_IN_SRC) {
    case 0: cf_src = 1; break;
    case 1: cf_src = bit(s.MSWH, F_CF); break;
    case 2: cf_src = bit(s.U_FLAGS, F_CF); break;
    default: cf_src = 0; break;
    }
    n.CN = cf_src ^ w.ALU_CF_IN_INV;

    // --- 74S181 x2
    uint8_t cn4;
    n.ALU_OUTPUT = ttl::alu181_8(n.X, n.Y, w.ALU_OP, w.ALU_MODE, n.CN, &cn4);
    n.ALU_CF = cn4;                                  // pino CN+4 do IC_ALU2
    n.ALU_FINAL_CF = n.ALU_CF ^ w.ALU_CF_OUT_INV;    // IC_XOR_2B

    // --- Shift-in: IC_ALUOUT_SHIFT (74LS151)
    switch (w.SHIFT_SRC) {
    case 0: n.SHIFT_IN = 0; break;                   // D0 = GND
    case 1: n.SHIFT_IN = bit(s.U_FLAGS, F_CF); break;
    case 2: n.SHIFT_IN = bit(s.MSWH, F_CF); break;
    case 3: n.SHIFT_IN = bit(n.ALU_OUTPUT, 0); break;
    case 4: n.SHIFT_IN = bit(n.ALU_OUTPUT, 7); break;
    default: n.SHIFT_IN = 1; break;                  // D5..D7 = VCC
    }

    // --- ZBUS: IC_ALUOUT1..4, select = ZBUS_OUT_SRC
    const uint8_t o = n.ALU_OUTPUT;
    switch (w.ZBUS_OUT_SRC) {
    case 0: n.ZBUS = o; break;                                        // bypass
    case 1: n.ZBUS = (uint8_t)((o >> 1) | (n.SHIFT_IN << 7)); break;  // direita
    case 2: n.ZBUS = (uint8_t)((o << 1) | n.SHIFT_IN); break;         // esquerda
    default: n.ZBUS = bit(o, 7) ? 0xFF : 0x00; break;                 // extensao de sinal
    }

    // --- ALU_ZF: 74LS27 x3 + 74LS11
    n.ALU_ZF = n.ZBUS == 0;

    // --- ALU_OF: IC_XOR_1A/1B/1C, IC_NOR_1A, IC_3NAND_1A/1B
    // not_add = NAND(NOR(op1,op2), op3, op0) -> 0 apenas quando ALU_OP == 1001 (A+B)
    const uint8_t op = w.ALU_OP;
    const uint8_t not_add = !(((op & 0x6) == 0) && (op & 8) && (op & 1));
    const uint8_t t = (bit(n.Y, 7) ^ bit(n.X, 7)) ^ not_add;
    n.ALU_OF = (uint8_t)(!t && (bit(n.X, 7) ^ bit(n.ZBUS, 7)));

    // --- Condicao (usa as SAIDAS dos registradores de flags: valores antes da borda)
    const uint8_t fl = w.COND_FLAGS_SRC ? s.U_FLAGS : s.MSWH;   // IC_U_CODE_FLAGS: A = MSWH, B = U
    const uint8_t zf = bit(fl, F_ZF), cf = bit(fl, F_CF), sf = bit(fl, F_SF), of = bit(fl, F_OF);
    uint8_t cmp1[8] = {zf, cf, sf, of, (uint8_t)(sf ^ of), (uint8_t)((sf ^ of) | zf), (uint8_t)(cf | zf), panel.dma_req};
    uint8_t cmp2[8] = {bit(s.MSWL, MSWL_CPU_MODE), panel.wait, n.INT_PENDING, panel.ext_input,
                       bit(s.MSWL, MSWL_DIR), bit(s.MSWL, MSWL_DISPLAY_REG_LOAD),
                       1, 1};                        // D6/D7 abertos no desenho -> TTL le 1
    n.CONDITION = (w.COND_SEL & 8) ? cmp2[w.COND_SEL & 7] : cmp1[w.COND_SEL & 7];
    n.FINAL_CONDITION = n.CONDITION ^ w.COND_INV;    // IC_XOR_2A
}

// Subida de BUF_CLK: U_FLAGS, MSW_H, MSW_L, G_L, G_H.
void Machine::alu_rise(const State& o) {
    const Microword& w = o.W;

    // ---------- U_FLAGS (IC_U_FLAGS1..4 -> IC_U_FLAGS) - sem clear
    uint8_t uzf, ucf, usf, uof;
    switch (w.U_ZF_IN_SRC) {
    case 0: uzf = bit(o.U_FLAGS, F_ZF); break;
    case 1: uzf = n.ALU_ZF; break;
    case 2: uzf = n.ALU_ZF & bit(o.U_FLAGS, F_ZF); break;   // IC_AND_1D
    default: uzf = 0; break;                                 // 1C3 = GND
    }
    switch (w.U_CF_IN_SRC) {
    case 0: ucf = bit(o.U_FLAGS, F_CF); break;
    case 1: ucf = n.ALU_FINAL_CF; break;
    case 2: ucf = bit(n.ALU_OUTPUT, 0); break;
    default: ucf = bit(n.ALU_OUTPUT, 7); break;
    }
    usf = w.U_SF_IN_SRC ? bit(n.ZBUS, 7) : bit(o.U_FLAGS, F_SF);
    uof = w.U_OF_IN_SRC ? n.ALU_OF : bit(o.U_FLAGS, F_OF);
    s.U_FLAGS = (uint8_t)(uzf << F_ZF | ucf << F_CF | usf << F_SF | uof << F_OF);

    // ---------- MSW_H (REG_FLAGS 74273, CLR = RESET)
    uint8_t zf, cf, sf, of;
    switch (w.ZF_IN_SRC) {                                    // IC_FLAGS1 (74S153)
    case 0: zf = bit(o.MSWH, F_ZF); break;
    case 1: zf = n.ALU_ZF; break;
    case 2: zf = n.ALU_ZF & bit(o.MSWH, F_ZF); break;        // IC_3AND_1B
    default: zf = bit(n.ZBUS, 0); break;
    }
    switch (w.CF_IN_SRC) {                                    // IC_FLAGS2 (74LS151)
    case 0: cf = bit(o.MSWH, F_CF); break;
    case 1: cf = n.ALU_FINAL_CF; break;
    case 2: cf = bit(n.ALU_OUTPUT, 0); break;
    case 3: cf = bit(n.ZBUS, 1); break;
    case 4: cf = bit(n.ALU_OUTPUT, 7); break;
    default: cf = 0; break;
    }
    switch (w.SF_IN_SRC) {                                    // IC_FLAGS3 (74S153)
    case 0: sf = bit(o.MSWH, F_SF); break;
    case 1: sf = bit(n.ZBUS, 7); break;
    case 2: sf = 0; break;
    default: sf = bit(n.ZBUS, 2); break;
    }
    switch (w.OF_IN_SRC) {                                    // IC_FLAGS4 (74LS151)
    case 0: of = bit(o.MSWH, F_OF); break;
    case 1: of = n.ALU_OF; break;
    case 2: of = bit(n.ZBUS, 7); break;
    case 3: of = bit(n.ZBUS, 3); break;
    case 4: of = bit(o.U_FLAGS, F_SF) ^ bit(n.ZBUS, 7); break; // IC_XOR_2C com U_SF registrado
    default: of = 0; break;
    }
    // IC_FLAGS5 (74LS157): A/B = STATUS_WRT, A = MSWH_12..15, B = ZBUS4..7.
    // Fiel ao desenho: com STATUS_WRT inativo (1) os bits 4..7 recebem ZBUS4..7.
    const uint8_t hi = w.STATUS_WRT ? (n.ZBUS & 0xF0) : (o.MSWH & 0xF0);
    s.MSWH = reset ? 0 : (uint8_t)(hi | zf << F_ZF | cf << F_CF | sf << F_SF | of << F_OF);

    // ---------- MSW_L e G (74LS377, sem clear; escrevem tambem durante o RESET)
    if (w.STATUS_WRT == 0) s.MSWL = n.ZBUS;
    if (w.GL_WRT == 0) s.GL = n.ZBUS;
    if (w.GH_WRT == 0) s.GH = n.ZBUS;
}

} // namespace baffa1
