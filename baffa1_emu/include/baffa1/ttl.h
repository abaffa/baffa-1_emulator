// Baffa-1 schematic-faithful emulator - modelos de CIs TTL
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#pragma once
#include <cstdint>

namespace baffa1 {
namespace ttl {

// 74181 em convencao de dados ativos em alto (como ligado no Baffa-1).
// Pino Cn: 1 = sem carry, 0 = carry. Pino Cn+4: 0 = carry de saida.
// Para cada bit, o 74181 forma
//     P = A | (B & S0) | (~B & S1)
//     Q = (A & ~B & S2) | (A & B & S3)
// Modo logico (M=1):     F = ~(P ^ Q)
// Modo aritmetico (M=0): F = P + Q + carry, propagado bit a bit.
// Os dois 74S181 em cascata (Cn+4 do baixo no Cn do alto) equivalem a uma soma de 8 bits.
inline uint8_t alu181_8(uint8_t a, uint8_t b, uint8_t s, uint8_t m, uint8_t cn_pin, uint8_t* cn4_pin) {
    const uint8_t s0 = (s & 1) ? 0xFF : 0, s1 = (s & 2) ? 0xFF : 0;
    const uint8_t s2 = (s & 4) ? 0xFF : 0, s3 = (s & 8) ? 0xFF : 0;
    const uint8_t p = (uint8_t)(a | (b & s0) | (~b & s1));
    const uint8_t q = (uint8_t)((a & ~b & s2) | (a & b & s3));
    if (m) {
        // Em modo logico o Cn+4 ainda reflete G/P internos; o microcodigo nao o usa
        // como resultado, mas o valor fisico e o do carry aritmetico.
        unsigned sum = (unsigned)p + (unsigned)q + (cn_pin ? 0u : 1u);
        *cn4_pin = (sum & 0x100) ? 0 : 1;
        return (uint8_t)~(p ^ q);
    }
    unsigned sum = (unsigned)p + (unsigned)q + (cn_pin ? 0u : 1u);
    *cn4_pin = (sum & 0x100) ? 0 : 1;
    return (uint8_t)sum;
}

} // namespace ttl
} // namespace baffa1
