// Baffa-1 schematic-faithful emulator - Registers Board (folha 3)
//
//  W_SRC = (BUS_TRISTATE | DISPLAY_REG_LOAD) ? PANEL_REGSEL : ALU_A_SRC[0..4]   (IC_WSRC1/2, IC_3NOR_2A)
//  W     = mux de 32 fontes (grupos 0..3 de 8)
//  K     = mux(ALU_B_SRC0..1): MDR_L, MDR_H, TDR_L, TDR_H                     (IC_ALU_B_K0..3)
//  Registradores 74LS377, todos com clock BUF_CLK e G = *_WRT (ativo baixo)
//  MAR <- ZBUS ou PC (74157, A/B = MAR_IN_SRC); MDR <- ZBUS ou DATA_BUS (MDR_IN_SRC)
//  SSP (KSP) acompanha as escritas de SP quando MSWL_CPU_MODE = 0 (IC31A/B, 74LS32)
//  Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/machine.h"

namespace baffa1 {

void Machine::registers_eval_w() {
    const Microword& w = s.W;
    const uint8_t display = w.DISPLAY_REG_LOAD;
    n.W_SRC = (n.BUS_TRISTATE || display) ? (uint8_t)(panel.regsel & 0x1F) : (uint8_t)(w.ALU_A_SRC & 0x1F);

    const uint8_t g = (n.W_SRC >> 3) & 3, r = n.W_SRC & 7;
    static const uint8_t State::* const grp[3][8] = {
        {&State::AL, &State::AH, &State::BL, &State::BH, &State::CL, &State::CH, &State::DL, &State::DH},
        {&State::SPL, &State::SPH, &State::BPL, &State::BPH, &State::SIL, &State::SIH, &State::DIL, &State::DIH},
        {&State::PCL, &State::PCH, &State::MARL, &State::MARH, &State::MDRL, &State::MDRH, &State::TDRL, &State::TDRH}};
    if (g < 3) {
        n.W = s.*grp[g][r];
    } else {
        switch (r) {
        case 0: n.W = s.SSPL; break;
        case 1: n.W = s.SSPH; break;
        case 2: n.W = s.INT_CODE; break;     // INT_VECTOR
        case 3: n.W = s.INT_MASKS; break;
        case 4: n.W = s.INT_STATUS; break;
        default: n.W = 0x00; break;          // sem driver: tratado como 0
        }
    }

    switch (w.ALU_B_SRC & 3) {
    case 0: n.K = s.MDRL; break;
    case 1: n.K = s.MDRH; break;
    case 2: n.K = s.TDRL; break;
    default: n.K = s.TDRH; break;
    }
}

void Machine::registers_rise(const State& o) {
    const Microword& w = o.W;
    const uint8_t z = n.ZBUS;
    // Durante o RESET o pipeline esta zerado e todos os *_WRT valem 0:
    // fiel ao desenho, todos estes registradores carregam o ZBUS.
    if (w.AL_WRT == 0) s.AL = z;
    if (w.AH_WRT == 0) s.AH = z;
    if (w.BL_WRT == 0) s.BL = z;
    if (w.BH_WRT == 0) s.BH = z;
    if (w.CL_WRT == 0) s.CL = z;
    if (w.CH_WRT == 0) s.CH = z;
    if (w.DL_WRT == 0) s.DL = z;
    if (w.DH_WRT == 0) s.DH = z;
    if (w.BPL_WRT == 0) s.BPL = z;
    if (w.BPH_WRT == 0) s.BPH = z;
    if (w.SIL_WRT == 0) s.SIL = z;
    if (w.SIH_WRT == 0) s.SIH = z;
    if (w.DIL_WRT == 0) s.DIL = z;
    if (w.DIH_WRT == 0) s.DIH = z;
    if (w.PCL_WRT == 0) s.PCL = z;
    if (w.PCH_WRT == 0) s.PCH = z;
    if (w.TDRL_WRT == 0) s.TDRL = z;
    if (w.TDRH_WRT == 0) s.TDRH = z;
    if (w.SPL_WRT == 0) s.SPL = z;
    if (w.SPH_WRT == 0) s.SPH = z;
    const bool kernel = ((o.MSWL >> MSWL_CPU_MODE) & 1) == 0;
    if (w.SPL_WRT == 0 && kernel) s.SSPL = z;            // G = OR(CPU_MODE, SPL_WRT)
    if (w.SPH_WRT == 0 && kernel) s.SSPH = z;
    if (w.MASK_FLAGS_WRT == 0) s.INT_MASKS = z;           // INT MASKS

    // MAR (IC_MAR_L_1.., 74157: A = ZBUS, B = PC)
    if (w.MARL_WRT == 0) s.MARL = w.MAR_IN_SRC ? o.PCL : z;
    if (w.MARH_WRT == 0) s.MARH = w.MAR_IN_SRC ? o.PCH : z;
    // MDR (IC_MDR_MUX_L/H, 74157: A = ZBUS, B = DATA_BUS)
    const uint8_t mdr_in = w.MDR_IN_SRC ? n.DATA_BUS : z;
    if (w.MDRL_WRT == 0) s.MDRL = mdr_in;
    if (w.MDRH_WRT == 0) s.MDRH = mdr_in;
}

} // namespace baffa1
