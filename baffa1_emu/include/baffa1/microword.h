// Baffa-1 schematic-faithful emulator - micro-instrucao de 120 bits
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#pragma once
#include <cstdint>
#include <string>

namespace baffa1 {

// Valores crus como saem do registrador de pipeline (74273), sem inverter.
// Sinais *_WRT sao ativos em nivel baixo (vao direto ao G dos 74LS377).
// RD, WR, INT_ACK, CLEAR_ALL_INTS, MDR_OUT_EN e PAGTBL_RAM_WE sao ativos em alto.
struct Microword {
    uint8_t raw[15] = {0};

    // ROM0 / ROM1
    uint8_t TYP;             // TYP1:TYP0
    uint8_t U_OFFSET;        // 7 bits (U_OFFSET6 = sinal)
    uint8_t COND_INV, COND_FLAGS_SRC, COND_SEL;  // COND_SEL 4 bits
    uint8_t U_ESCAPE_0;
    // ROM2
    uint8_t U_ZF_IN_SRC, U_CF_IN_SRC, U_SF_IN_SRC, U_OF_IN_SRC;
    uint8_t IR_WRT, STATUS_WRT;
    // ROM3 / ROM4
    uint8_t SHIFT_SRC, ZBUS_OUT_SRC, ALU_A_SRC;  // ALU_A_SRC 6 bits
    uint8_t ALU_OP, ALU_MODE;
    // ROM5 / ROM6
    uint8_t ALU_CF_IN_SRC, ALU_CF_IN_INV, ZF_IN_SRC, ALU_CF_OUT_INV, CF_IN_SRC; // CF_IN_SRC 3 bits
    uint8_t SF_IN_SRC, OF_IN_SRC, RD, WR;
    // ROM7
    uint8_t ALU_B_SRC, DISPLAY_REG_LOAD, DL_WRT, DH_WRT, CL_WRT, CH_WRT;
    // ROM8
    uint8_t BL_WRT, BH_WRT, AL_WRT, AH_WRT, MDR_IN_SRC, MDR_OUT_SRC, MDR_OUT_EN, MDRL_WRT;
    // ROM9
    uint8_t MDRH_WRT, TDRL_WRT, TDRH_WRT, DIL_WRT, DIH_WRT, SIL_WRT, SIH_WRT, MARL_WRT;
    // ROM10
    uint8_t MARH_WRT, BPL_WRT, BPH_WRT, PCL_WRT, PCH_WRT, SPL_WRT, SPH_WRT, U_ESCAPE_1;
    // ROM11
    uint8_t U_ESC_IN_SRC, INT_VECTOR_WRT, MASK_FLAGS_WRT, MAR_IN_SRC, INT_ACK, CLEAR_ALL_INTS, PTB_WRT, PAGTBL_RAM_WE;
    // ROM12
    uint8_t MDR_TO_PAGTBL_EN, FORCE_USER_PTB, IC6_SPARE, GL_WRT, GH_WRT;
    // ROM13 / ROM14
    uint8_t IMM;
    uint8_t IC2_SPARE;

    void decode();               // preenche os campos a partir de raw[]
    std::string describe() const; // texto curto com os sinais ativos
};

} // namespace baffa1
