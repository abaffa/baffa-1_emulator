// Baffa-1 schematic-faithful emulator - estado, redes e maquina
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#pragma once
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>
#include <functional>
#include "baffa1/config.h"
#include "baffa1/microword.h"
#include "baffa1/devices.h"

namespace baffa1 {

// Bits do MSW_L (REG_STATUS, placa ALU)
enum : uint8_t {
    MSWL_DMA_ACK = 0, MSWL_INTERRUPT_ENABLE = 1, MSWL_CPU_MODE = 2, MSWL_PAGING_EN = 3,
    MSWL_HALT = 4, MSWL_DISPLAY_REG_LOAD = 5, MSWL_14 = 6, MSWL_DIR = 7
};
// Bits do MSW_H (REG_FLAGS) e do U_FLAGS
enum : uint8_t { F_ZF = 0, F_CF = 1, F_SF = 2, F_OF = 3 };

// ---------------------------------------------------------------------------
// Estado: tudo o que e guardado em flip-flops ou memoria.
// Cada campo corresponde a um CI do esquematico (comentario = folha/CI).
// ---------------------------------------------------------------------------
struct State {
    // Controller (folha 1)
    uint16_t U_AD = 0;          // IC_U_ADDRESS_01/02 (74273), 14 bits
    Microword W;                // IC_RO01..IC_RO15 (74273) - pipeline
    uint8_t IR = 0;             // REG_IR (74LS377)

    // ALU (folha 2)
    uint8_t U_FLAGS = 0;        // IC_U_FLAGS (74273, CLR em VCC)
    uint8_t MSWH = 0;           // REG_FLAGS (74273, CLR = RESET)
    uint8_t MSWL = 0;           // REG_STATUS (74LS377, sem clear)
    uint8_t GL = 0, GH = 0;     // REG_GL / REG_GH (74LS377)

    // Registers (folha 3) - todos 74LS377
    uint8_t AL = 0, AH = 0, BL = 0, BH = 0, CL = 0, CH = 0, DL = 0, DH = 0;
    uint8_t BPL = 0, BPH = 0, SPL = 0, SPH = 0, SSPL = 0, SSPH = 0;
    uint8_t SIL = 0, SIH = 0, DIL = 0, DIH = 0, PCL = 0, PCH = 0;
    uint8_t TDRL = 0, TDRH = 0, MARL = 0, MARH = 0, MDRL = 0, MDRH = 0;
    uint8_t INT_MASKS = 0;

    // Memory/BIOS (folha 4)
    uint8_t PTB = 0;            // PTB (74LS377)

    // Interrupts/Clk (folha 5)
    uint8_t INT_FF = 0;         // IC_INT_REQ_0A..3B (74LS74 x8)
    uint8_t INT_STATUS = 0;     // INT_STATUS_REG (74273, clock = CLK)
    uint8_t INT_CODE = 0;       // INT_CODE_REG (74LS377, clock = CLK)

    uint16_t pc() const { return (uint16_t)(PCH << 8 | PCL); }
    uint16_t mar() const { return (uint16_t)(MARH << 8 | MARL); }
};

// ---------------------------------------------------------------------------
// Redes combinacionais, recalculadas a partir do estado a cada fase.
// ---------------------------------------------------------------------------
struct Nets {
    // Controller
    uint16_t U_ADDER = 0;       // 74LS283 x4
    uint8_t MUX = 0;            // MUX_B:MUX_A
    uint16_t U_ADDRESS_IN = 0;  // saida dos 74S153 (entrada do U_ADDRESS)
    uint8_t FINAL_CONDITION = 0, CONDITION = 0;
    uint8_t ANY_INTERRUPTION = 0, INT_PENDING = 0, INT_REQUEST = 0;
    uint8_t INT_ENCODER = 0;    // saida do 74LS148 ja posicionada (bits 1..3)
    // ALU
    uint8_t W_SRC = 0, W = 0, X = 0, K = 0, Y = 0;
    uint8_t CN = 0;             // pino Cn do 74S181 baixo
    uint8_t ALU_OUTPUT = 0, ALU_CF = 0, ALU_FINAL_CF = 0;
    uint8_t SHIFT_IN = 0, ZBUS = 0, ALU_ZF = 0, ALU_OF = 0;
    // Barramento externo / memoria
    uint8_t BUS_TRISTATE = 0;
    uint8_t BUS_RD = 0, BUS_WR = 0, BUS_MEM_IO = 0;  // ativos em alto aqui
    uint8_t MEMORY_IO = 0, PAGE_PRESENT = 0, PAGE_WRITEABLE = 0;
    uint16_t PT_INDEX = 0;      // endereco da tabela de paginas (13 bits)
    uint16_t PT_DATA = 0;       // DQ da tabela (L | H<<8)
    uint32_t ADDRESS = 0;       // ADDRESS_BUS[0..21]
    int IO_SEL = -1;            // 0..7 = FF80..FFF0, -1 = nao e I/O
    uint8_t DATA_BUS = 0;
    bool DATA_DRIVEN = false;
};

// Painel (folha 6): chaves e estado do operador.
struct Panel {
    uint8_t regsel = 0;         // PANEL_REGSEL_0..4
    uint32_t address = 0;       // chaves de endereco
    uint8_t data = 0;           // chaves de dados
    uint8_t rd = 0, wr = 0, mem_io = 1;
    uint8_t dma_req = 0, wait = 0, ext_input = 0;
};

// Opcoes de execucao (nao mudam o hardware).
struct Options {
    bool trace_micro = false;   // uma linha por micro-ciclo
    bool trace_instr = false;   // uma linha por instrucao (post-fetch)
    bool warn_hazards = true;   // avisos de temporizacao/contencao
    bool random_power_on = false;
    unsigned seed = 1;
    FILE* trace_out = stderr;
};

class Machine {
public:
    Machine();

    // Carga
    bool load_microcode(const std::string& dir);   // rom0..rom14
    bool load_bios(const std::string& file);
    bool load_disk(const std::string& file);
    bool save_disk(const std::string& file) const;

    // Controle
    void power_on();                 // estado inicial (zeros ou aleatorio)
    void set_reset(bool asserted);   // chave RESET do painel
    void cycle();                    // um ciclo completo de clock (subida + descida)
    uint64_t cycles() const { return cycle_count; }
    uint64_t instructions() const { return instr_count; }

    State s;
    Nets n;
    Panel panel;
    Options opt;
    Devices dev;

    // Memorias
    std::vector<uint8_t> urom[BAFFA1_UROM_COUNT];
    std::vector<uint8_t> bios, lowmem, highmem, pt_l, pt_h;

    // Ganchos
    std::function<void(Machine&)> on_instruction;   // chamado a cada post-fetch

    uint64_t warnings = 0;

private:
    bool reset = false;
    uint64_t cycle_count = 0, instr_count = 0;

    void eval();                     // todas as redes combinacionais
    void rising_edge();              // BUF_CLK / CLK sobem
    void falling_edge();             // ~BUF_CLK / ~BUF_CLK2 sobem

    // Placas (um arquivo .cpp cada)
    void controller_eval();
    void controller_rise(const State& o);
    void controller_fall();
    void alu_eval();
    void alu_rise(const State& o);
    void registers_eval_w();
    void registers_rise(const State& o);
    void memory_eval();
    uint8_t memory_read(uint32_t addr, int io_sel, bool mem_io);
    void memory_fall();
    void intclk_eval();
    void intclk_rise(const State& o);
    void intclk_irq_lines();

    void warn(const char* fmt, ...);
    uint8_t last_irq_lines = 0;
    struct Strobe { bool on; int sel; uint32_t addr; bool rd, wr; uint8_t data; };
    Strobe pending = {false, -1, 0, false, false, 0};   // pulso de I/O ainda aberto
};

} // namespace baffa1
