// Baffa-1 schematic-faithful emulator - perifericos do barramento de I/O
// Mapa (A4..A6 no 74LS138 de I/O, faixa xxFF80..xxFFFF):
//   FF80 UART0 (16550)  FF90 UART1  FFA0 RTC (M48T02)  FFB0 PIO / POST
//   FFD0 IDE (CF/PATA, 8 bits)  FFE0 TIMER (8253)
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#pragma once
#include <cstdint>
#include <deque>
#include <vector>
#include <string>
#include <functional>

namespace baffa1 {

struct Uart16550 {
    std::deque<uint8_t> rx;          // fila do host (linha serial) -> UART
    std::function<void(uint8_t)> tx; // CPU -> terminal
    uint8_t ier = 0, lcr = 0, mcr = 0, scr = 0, dll = 3, dlm = 0, fcr = 0;
    uint8_t rbr = 0;                 // registrador de recepcao (FIFO desligada: 1 byte)
    bool dr = false;                 // Data Ready
    uint32_t char_cycles = 2000;     // ciclos de clock por caractere na linha serial
    uint32_t wait = 0;
    uint8_t read(int reg, bool side_effect);
    void write(int reg, uint8_t v);
    void tick();                     // traz o proximo byte da linha para o RBR
    bool irq() const { return (ier & 1) && dr; }   // INTR: dado recebido com interrupcao habilitada
};

struct Ide {
    std::vector<uint8_t> disk;       // imagem crua, setores de 512 bytes
    uint8_t reg[8] = {0};
    uint8_t idle = 0x50;             // DRDY + DSC em repouso (0x00 no emulador antigo)
    uint8_t status = 0x50;
    uint32_t extra = 0;              // bytes extras de DRQ por comando (1 no emulador antigo)
    uint32_t pos = 0, remaining = 0;
    bool writing = false, dirty = false;
    bool identifying = false;        // IDENTIFY DEVICE (ECh): 512 bytes de ident
    uint8_t ident[512] = {0};
    void build_ident();
    uint32_t lba() const;
    uint8_t read(int r, bool side_effect);
    void write(int r, uint8_t v);
};

struct Rtc {                         // M48T02: FFA0..FFA7 RAM, FFA8 ctrl, FFA9..FFAF hora (BCD)
    uint8_t ram[16] = {0};
    long long offset = 0;            // diferenca em segundos para o relogio do host
    uint8_t read(int r);
    void write(int r, uint8_t v);
};

struct Timer8253 {                   // modelo simples: contadores livres
    uint16_t count[3] = {0}, reload[3] = {0};
    uint8_t ctrl = 0;
    bool lo_next[3] = {true, true, true};
    uint8_t read(int r);
    void write(int r, uint8_t v);
    void tick();
};

struct Devices {
    Uart16550 uart0, uart1;
    Ide ide;
    Rtc rtc;
    Timer8253 timer;
    uint8_t post = 0, pio[4] = {0};

    // Leitura combinacional (sem efeito colateral) ou com efeito (fim do RD)
    uint8_t read(int sel, uint32_t addr, bool side_effect);
    void write(int sel, uint32_t addr, uint8_t v);
    // Linhas INT_REQ_0..7 (nivel); a placa de interrupcoes detecta a borda.
    uint8_t irq_lines() const;
};

} // namespace baffa1
