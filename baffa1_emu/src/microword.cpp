// Baffa-1 schematic-faithful emulator - decodificacao da micro-instrucao
// Mapeamento de bits tirado da Controller Board (IC_RO01..IC_RO15).
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/microword.h"
#include <cstdio>

namespace baffa1 {

static inline uint8_t b(uint8_t v, int n) { return (v >> n) & 1; }

void Microword::decode() {
    const uint8_t* r = raw;
    // IC_RO01: TYP0 TYP1 U_OFFSET0..5
    TYP = r[0] & 3;
    // IC_RO02: U_OFFSET6 COND_INV COND_FLAGS_SRC COND_SEL0..3 U_ESCAPE_0
    U_OFFSET = (uint8_t)(((r[1] & 1) << 6) | ((r[0] >> 2) & 0x3F));
    COND_INV = b(r[1], 1);
    COND_FLAGS_SRC = b(r[1], 2);
    COND_SEL = (r[1] >> 3) & 0x0F;
    U_ESCAPE_0 = b(r[1], 7);
    // IC_RO03: U_ZF_IN_SRC0..1 U_CF_IN_SRC0..1 U_SF_IN_SRC U_OF_IN_SRC IR_WRT STATUS_WRT
    U_ZF_IN_SRC = r[2] & 3;
    U_CF_IN_SRC = (r[2] >> 2) & 3;
    U_SF_IN_SRC = b(r[2], 4);
    U_OF_IN_SRC = b(r[2], 5);
    IR_WRT = b(r[2], 6);
    STATUS_WRT = b(r[2], 7);
    // IC_RO04: SHIFT_SRC0..2 ZBUS_OUT_SRC0..1 ALU_A_SRC0..2
    SHIFT_SRC = r[3] & 7;
    ZBUS_OUT_SRC = (r[3] >> 3) & 3;
    // IC_RO05: ALU_A_SRC3..5 ALU_OP0..3 ALU_MODE
    ALU_A_SRC = (uint8_t)(((r[3] >> 5) & 7) | ((r[4] & 7) << 3));
    ALU_OP = (r[4] >> 3) & 0x0F;
    ALU_MODE = b(r[4], 7);
    // IC_RO06: ALU_CF_IN_SRC0..1 ALU_CF_IN_INV ZF_IN_SRC0..1 ALU_CF_OUT_INV CF_IN_SRC0..1
    ALU_CF_IN_SRC = r[5] & 3;
    ALU_CF_IN_INV = b(r[5], 2);
    ZF_IN_SRC = (r[5] >> 3) & 3;
    ALU_CF_OUT_INV = b(r[5], 5);
    // IC_RO07: CF_IN_SRC2 SF_IN_SRC0..1 OF_IN_SRC0..2 RD WR
    CF_IN_SRC = (uint8_t)(((r[5] >> 6) & 3) | ((r[6] & 1) << 2));
    SF_IN_SRC = (r[6] >> 1) & 3;
    OF_IN_SRC = (r[6] >> 3) & 7;
    RD = b(r[6], 6);
    WR = b(r[6], 7);
    // IC_RO08: ALU_B_SRC0..2 DISPLAY_REG_LOAD DL DH CL CH _WRT
    ALU_B_SRC = r[7] & 7;
    DISPLAY_REG_LOAD = b(r[7], 3);
    DL_WRT = b(r[7], 4); DH_WRT = b(r[7], 5); CL_WRT = b(r[7], 6); CH_WRT = b(r[7], 7);
    // IC_RO09
    BL_WRT = b(r[8], 0); BH_WRT = b(r[8], 1); AL_WRT = b(r[8], 2); AH_WRT = b(r[8], 3);
    MDR_IN_SRC = b(r[8], 4); MDR_OUT_SRC = b(r[8], 5); MDR_OUT_EN = b(r[8], 6); MDRL_WRT = b(r[8], 7);
    // IC_RO10
    MDRH_WRT = b(r[9], 0); TDRL_WRT = b(r[9], 1); TDRH_WRT = b(r[9], 2); DIL_WRT = b(r[9], 3);
    DIH_WRT = b(r[9], 4); SIL_WRT = b(r[9], 5); SIH_WRT = b(r[9], 6); MARL_WRT = b(r[9], 7);
    // IC_RO11
    MARH_WRT = b(r[10], 0); BPL_WRT = b(r[10], 1); BPH_WRT = b(r[10], 2); PCL_WRT = b(r[10], 3);
    PCH_WRT = b(r[10], 4); SPL_WRT = b(r[10], 5); SPH_WRT = b(r[10], 6); U_ESCAPE_1 = b(r[10], 7);
    // IC_RO12
    U_ESC_IN_SRC = b(r[11], 0); INT_VECTOR_WRT = b(r[11], 1); MASK_FLAGS_WRT = b(r[11], 2);
    MAR_IN_SRC = b(r[11], 3); INT_ACK = b(r[11], 4); CLEAR_ALL_INTS = b(r[11], 5);
    PTB_WRT = b(r[11], 6); PAGTBL_RAM_WE = b(r[11], 7);
    // IC_RO13: MDR_TO_PAGTBL_EN FORCE_USER_PTB IC6_3..6 GL_WRT GH_WRT
    MDR_TO_PAGTBL_EN = b(r[12], 0); FORCE_USER_PTB = b(r[12], 1);
    IC6_SPARE = (r[12] >> 2) & 0x0F;
    GL_WRT = b(r[12], 6); GH_WRT = b(r[12], 7);
    // IC_RO14 / IC_RO15
    IMM = r[13];
    IC2_SPARE = r[14];
}

std::string Microword::describe() const {
    static const char* typn[4] = {"offset", "branch", "pre-fetch", "post-fetch"};
    char buf[512];
    int off = (U_OFFSET & 0x40) ? (int)U_OFFSET - 128 : (int)U_OFFSET;
    int n = snprintf(buf, sizeof buf, "%s%+d", typn[TYP], off);
    std::string s(buf, n);
    if (TYP == 1) { snprintf(buf, sizeof buf, " cond=%s%d%s", COND_INV ? "!" : "", COND_SEL, COND_FLAGS_SRC ? "u" : ""); s += buf; }
    snprintf(buf, sizeof buf, " A=%02d B=%d op=%X%c", ALU_A_SRC, ALU_B_SRC, ALU_OP, ALU_MODE ? 'L' : 'A'); s += buf;
    if (ALU_B_SRC < 4) { snprintf(buf, sizeof buf, " imm=%02X", IMM); s += buf; }
    if (RD) s += " RD";
    if (WR) s += " WR";
    if (MDR_OUT_EN) s += MDR_OUT_SRC ? " MDRH->D" : " MDRL->D";
    struct { uint8_t v; const char* n; } w[] = {
        {IR_WRT, "IR"}, {STATUS_WRT, "MSWL"}, {AL_WRT, "AL"}, {AH_WRT, "AH"}, {BL_WRT, "BL"}, {BH_WRT, "BH"},
        {CL_WRT, "CL"}, {CH_WRT, "CH"}, {DL_WRT, "DL"}, {DH_WRT, "DH"}, {GL_WRT, "GL"}, {GH_WRT, "GH"},
        {MDRL_WRT, "MDRL"}, {MDRH_WRT, "MDRH"}, {TDRL_WRT, "TDRL"}, {TDRH_WRT, "TDRH"},
        {DIL_WRT, "DIL"}, {DIH_WRT, "DIH"}, {SIL_WRT, "SIL"}, {SIH_WRT, "SIH"},
        {MARL_WRT, "MARL"}, {MARH_WRT, "MARH"}, {BPL_WRT, "BPL"}, {BPH_WRT, "BPH"},
        {PCL_WRT, "PCL"}, {PCH_WRT, "PCH"}, {SPL_WRT, "SPL"}, {SPH_WRT, "SPH"},
        {PTB_WRT, "PTB"}, {MASK_FLAGS_WRT, "MASKS"}, {INT_VECTOR_WRT, "IVEC"}};
    std::string ws;
    for (auto& e : w) if (e.v == 0) { ws += ws.empty() ? "" : ","; ws += e.n; }
    if (!ws.empty()) s += " W:" + ws;
    if (PAGTBL_RAM_WE) s += " PTWE";
    if (INT_ACK) s += " IACK";
    if (CLEAR_ALL_INTS) s += " ICLR";
    return s;
}

} // namespace baffa1
