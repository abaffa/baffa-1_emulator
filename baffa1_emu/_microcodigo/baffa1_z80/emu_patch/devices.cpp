// Baffa-1 schematic-faithful emulator - perifericos
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/devices.h"
#include <ctime>

namespace baffa1 {

// ---------------------------------------------------------------- UART 16550
uint8_t Uart16550::read(int reg, bool side_effect) {
    const bool dlab = lcr & 0x80;
    switch (reg & 7) {
    case 0:
        if (dlab) return dll;
        if (side_effect) { dr = false; wait = char_cycles; }  // proximo byte chega um tempo de caractere depois
        return rbr;
    case 1: return dlab ? dlm : ier;
    case 2: return (ier & 1) && dr ? 0x04 : 0x01;          // IIR
    case 3: return lcr;
    case 4: return mcr;
    case 5: return (uint8_t)(0x60 | (dr ? 1 : 0));         // THRE + TEMT sempre, DR com dado
    case 6: return 0xB0;                                   // MSR: CTS, DSR, DCD
    default: return scr;
    }
}

void Uart16550::tick() {
    // A fila do host chega um byte por tempo de caractere, sem sobrescrever o RBR:
    // o operador nao digita mais rapido que a CPU le, entao nao modelamos overrun.
    if (dr) return;
    if (wait) { wait--; return; }
    if (!rx.empty()) {
        rbr = rx.front();
        rx.pop_front();
        dr = true;
    }
}

void Uart16550::write(int reg, uint8_t v) {
    const bool dlab = lcr & 0x80;
    switch (reg & 7) {
    case 0: if (dlab) dll = v; else if (tx) tx(v); break;
    case 1: if (dlab) dlm = v; else ier = v; break;
    case 2: fcr = v; break;
    case 3: lcr = v; break;
    case 4: mcr = v; break;
    case 7: scr = v; break;
    default: break;
    }
}

// ---------------------------------------------------------------- IDE (8 bits, LBA)
uint32_t Ide::lba() const {
    return (uint32_t)reg[3] | ((uint32_t)reg[4] << 8) | ((uint32_t)reg[5] << 16) | ((uint32_t)(reg[6] & 0x0F) << 24);
}

uint8_t Ide::read(int r, bool side_effect) {
    r &= 7;
    if (r == 7) return status;
    if (r == 1) return 0;                                  // sem erro
    if (r == 0) {
        if (identifying && (status & 0x08)) {
            uint8_t v = ident[pos & 511];
            if (side_effect) {
                pos++;
                if (--remaining == 0) { status = idle; identifying = false; }
            }
            return v;
        }
        if (!(status & 0x08) || writing) return 0xFF;
        uint8_t v = pos < disk.size() ? disk[pos] : 0;
        if (side_effect) {
            pos++;
            if (--remaining == 0) status = idle;           // fim do DRQ
        }
        return v;
    }
    return reg[r];
}

void Ide::write(int r, uint8_t v) {
    r &= 7;
    if (r == 0) {
        if ((status & 0x08) && writing) {
            if (pos >= disk.size()) disk.resize(pos + 512, 0);
            disk[pos++] = v;
            dirty = true;
            if (--remaining == 0) { status = idle; writing = false; }
        }
        return;
    }
    if (r != 7) { reg[r] = v; return; }
    switch (v) {                                           // comando
    case 0xEC:                                             // IDENTIFY DEVICE (como um cartao CF)
        build_ident();
        identifying = true; writing = false;
        pos = 0; remaining = 512;
        status = (uint8_t)(idle | 0x08);
        break;
    case 0x20: case 0x21: case 0x30: case 0x31: {
        identifying = false;
        uint32_t n = reg[2] ? reg[2] : 256;
        pos = lba() * 512u;
        remaining = n * 512u + extra;
        writing = (v & 0xF0) == 0x30;
        if (!writing && pos + remaining > disk.size()) disk.resize(pos + remaining, 0);
        status = (uint8_t)(idle | 0x08);                  // + DRQ
        break;
    }
    default:                                               // reset, set feature, sleep...
        status = idle; remaining = 0; writing = false;
        break;
    }
}

// Palavras de identificacao de um cartao CF em modo LBA (ATA, palavras little-endian,
// strings com os bytes de cada palavra trocados).
void Ide::build_ident() {
    for (auto& b : ident) b = 0;
    auto wr = [&](int w, uint16_t v) { ident[2 * w] = (uint8_t)(v & 0xFF); ident[2 * w + 1] = (uint8_t)(v >> 8); };
    auto str = [&](int w, int n, const char* s) {
        for (int i = 0; i < 2 * n; i++) {
            char c = *s ? *s++ : ' ';
            ident[2 * w + (i ^ 1)] = (uint8_t)c;
        }
    };
    uint32_t sectors = (uint32_t)(disk.size() / 512);
    if (sectors == 0) sectors = 1;
    wr(0, 0x848A);                                         // assinatura CFA
    wr(1, (uint16_t)(sectors / (16 * 63) > 16383 ? 16383 : sectors / (16 * 63)));
    wr(3, 16); wr(6, 63);
    str(10, 10, "BAFFA1-0001");
    str(23, 4, "1.0");
    str(27, 20, "Baffa-1 IDE/CF (baffa1emu)");
    wr(47, 0x0001);
    wr(49, 0x0200);                                        // LBA suportado
    wr(53, 0x0001);
    wr(60, (uint16_t)(sectors & 0xFFFF)); wr(61, (uint16_t)(sectors >> 16));
    wr(83, 0x0004);                                        // conjunto de comandos CFA
}

// ---------------------------------------------------------------- RTC M48T02
static uint8_t to_bcd(int v) { return (uint8_t)(((v / 10) << 4) | (v % 10)); }
static int from_bcd(uint8_t v) { return (v >> 4) * 10 + (v & 0x0F); }

uint8_t Rtc::read(int r) {
    r &= 15;
    if (r < 9) return ram[r];
    time_t t = time(nullptr) + (time_t)offset;
    struct tm tmv;
#if defined(_WIN32)
    localtime_s(&tmv, &t);
#else
    localtime_r(&t, &tmv);
#endif
    switch (r) {
    case 9: return to_bcd(tmv.tm_sec);
    case 10: return to_bcd(tmv.tm_min);
    case 11: return to_bcd(tmv.tm_hour);
    case 12: return to_bcd(tmv.tm_wday);
    case 13: return to_bcd(tmv.tm_mday);
    case 14: return to_bcd(tmv.tm_mon + 1);
    default: return to_bcd(tmv.tm_year % 100);
    }
}

void Rtc::write(int r, uint8_t v) {
    r &= 15;
    if (r < 9) { ram[r] = v; return; }
    time_t now = time(nullptr);
    time_t t = now + (time_t)offset;
    struct tm tmv;
#if defined(_WIN32)
    localtime_s(&tmv, &t);
#else
    localtime_r(&t, &tmv);
#endif
    const int x = from_bcd(v);
    switch (r) {
    case 9: tmv.tm_sec = x; break;
    case 10: tmv.tm_min = x; break;
    case 11: tmv.tm_hour = x; break;
    case 12: return;
    case 13: tmv.tm_mday = x; break;
    case 14: tmv.tm_mon = x - 1; break;
    default: tmv.tm_year = 100 + x; break;
    }
    offset = (long long)(mktime(&tmv) - now);
}

// ---------------------------------------------------------------- Timer 8253 (simplificado)
uint8_t Timer8253::read(int r) {
    r &= 3;
    if (r == 3) return ctrl;
    return (uint8_t)(count[r] & 0xFF);
}

void Timer8253::write(int r, uint8_t v) {
    r &= 3;
    if (r == 3) { ctrl = v; const int c = (v >> 6) & 3; if (c < 3) lo_next[c] = true; return; }
    if (lo_next[r]) reload[r] = (uint16_t)((reload[r] & 0xFF00) | v);
    else reload[r] = (uint16_t)((reload[r] & 0x00FF) | (v << 8));
    lo_next[r] = !lo_next[r];
    count[r] = reload[r];
}

void Timer8253::tick() {
    for (int i = 0; i < 3; i++) count[i] = count[i] ? (uint16_t)(count[i] - 1) : reload[i];
}

// ---------------------------------------------------------------- barramento de I/O
uint8_t Devices::read(int sel, uint32_t addr, bool side_effect) {
    const int r = (int)(addr & 0x0F);
    switch (sel) {
    case 0: return uart0.read(r, side_effect);
    case 1: return uart1.read(r, side_effect);
    case 2: return rtc.read(r);
    case 3: return r < 4 ? pio[r] : 0;
    case 5: return ide.read(r, side_effect);
    case 6: return timer.read(r);
    default: return 0x00;                                  // sem dispositivo: pull-down
    }
}

void Devices::write(int sel, uint32_t addr, uint8_t v) {
    const int r = (int)(addr & 0x0F);
    switch (sel) {
    case 0: uart0.write(r, v); break;
    case 1: uart1.write(r, v); break;
    case 2: rtc.write(r, v); break;
    case 3: if (r < 4) pio[r] = v; if (r == 0) post = v; break;
    case 5: ide.write(r, v); break;
    case 6: timer.write(r, v); break;
    default: break;
    }
}

uint8_t Devices::irq_lines() const {
    // UART0 na INT_REQ_7, como no emulador original e no kernel do Sol-1.
    return (uint8_t)(uart0.irq() ? 0x80 : 0x00);
}

} // namespace baffa1
