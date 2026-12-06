// Baffa-1 schematic-faithful emulator - Interrupts / Clk Board (folha 5)
//
//  INT_REQ_n -> CLK de um 74LS74 (D = VCC): pedido por BORDA de subida.
//  CLR_n = AND(~CLEAR_ALL_INTS, Yn do IC_INT_ACK)  (74LS138: A..C = INT_VECTOR_1..3, G1 = INT_ACK)
//  INT_STATUS_REG (74273, clock CLK) sincroniza os 8 pedidos.
//  NAND_MASKS (74LS00): entrada k do 74LS148 = NAND(INT_MASKS_j, INT_STATUS_j), j = 7-k
//      -> IRQ0 tem a maior prioridade. EO do 74LS148 = INT_REQUEST.
//  INT_CODE_REG (74LS377, clock CLK, G = INT_VECTOR_WRT): bits 1..3 = A0..A2 do 74LS148.
//  INT_PENDING = INT_REQUEST AND MSWL_INTERRUPT_ENABLE (IC_ANDD)
//  ANY_INTERRUPTION = INT_PENDING OR DMA_REQ (IC_OR_1A/1B)
//  Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/machine.h"

namespace baffa1 {

static inline uint8_t bit(uint8_t v, int n) { return (v >> n) & 1; }

// Mascara de CLR ativo (1 = flip-flop sendo limpo) vinda da micro-instrucao atual.
static uint8_t clear_mask(const Microword& w, uint8_t int_code) {
    if (w.CLEAR_ALL_INTS) return 0xFF;
    if (w.INT_ACK) return (uint8_t)(1u << ((int_code >> 1) & 7));
    return 0;
}

void Machine::intclk_irq_lines() {
    const uint8_t lines = dev.irq_lines();
    const uint8_t rising = (uint8_t)(lines & ~last_irq_lines);
    last_irq_lines = lines;
    const uint8_t clr = clear_mask(s.W, s.INT_CODE);
    s.INT_FF = (uint8_t)((s.INT_FF | rising) & ~clr);   // CLR tem prioridade
}

void Machine::intclk_eval() {
    // CLR assincrono: enquanto a palavra atual faz ACK/CLEAR, o flip-flop fica em 0
    s.INT_FF &= (uint8_t)~clear_mask(s.W, s.INT_CODE);

    const uint8_t active = (uint8_t)(s.INT_STATUS & s.INT_MASKS);  // NAND = 0 -> entrada ativa
    n.INT_REQUEST = active != 0;
    uint8_t code = 7;                                  // A2..A0 invertidos do 148
    for (int j = 0; j < 8; j++) {
        if (active & (1u << j)) { code = (uint8_t)j; break; }  // menor j = maior prioridade
    }
    n.INT_ENCODER = (uint8_t)((code & 7) << 1);
    n.INT_PENDING = n.INT_REQUEST & bit(s.MSWL, MSWL_INTERRUPT_ENABLE);
    n.ANY_INTERRUPTION = n.INT_PENDING | panel.dma_req;
}

void Machine::intclk_rise(const State& o) {
    s.INT_STATUS = o.INT_FF;                           // CLR do 74273 em VCC
    // Sem pedido ativo o 74LS148 mostra 111 nas saidas (vetor 14); o desenho grava assim mesmo.
    if (o.W.INT_VECTOR_WRT == 0) s.INT_CODE = n.INT_ENCODER;
}

} // namespace baffa1
