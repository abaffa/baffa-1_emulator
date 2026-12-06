// Baffa-1 schematic-faithful emulator - escalonador de bordas
//
// Um ciclo de clock tem duas bordas:
//   subida de BUF_CLK (e CLK): U_ADDRESS, IR, U_FLAGS, MSW_H, MSW_L, G, registradores 74LS377,
//       PTB, INT_STATUS_REG, INT_CODE_REG. Todos amostram as redes ao mesmo tempo
//       (lemos de uma copia do estado anterior e gravamos no novo).
//   subida de ~BUF_CLK (descida de CLK): fim dos pulsos RD/WR/WE da palavra atual;
//       o pipeline (IC_RO01..15) carrega ROM[U_AD].
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/machine.h"
#include <cstdarg>
#include <cstdlib>
#include <cstring>
#include <random>

namespace baffa1 {

Machine::Machine() {
    for (auto& r : urom) r.assign(BAFFA1_UROM_WORDS, 0);
    bios.assign(BAFFA1_BIOS_SIZE, 0xFF);
    lowmem.assign(BAFFA1_LOWMEM_SIZE, 0);
    highmem.assign((size_t)BAFFA1_HIGHMEM_CHIPS * BAFFA1_HIGHMEM_CHIP, 0);
    pt_l.assign(BAFFA1_PAGETABLE_SIZE, 0);
    pt_h.assign(BAFFA1_PAGETABLE_SIZE, 0);
}

static bool read_file(const std::string& name, std::vector<uint8_t>& out) {
    FILE* f = fopen(name.c_str(), "rb");
    if (!f) return false;
    out.clear();
    uint8_t buf[65536];
    size_t k;
    while ((k = fread(buf, 1, sizeof buf, f)) > 0) out.insert(out.end(), buf, buf + k);
    fclose(f);
    return true;
}

bool Machine::load_microcode(const std::string& dir) {
    for (int i = 0; i < BAFFA1_UROM_COUNT; i++) {
        std::vector<uint8_t> d;
        std::string name = dir + "/rom" + std::to_string(i);
        if (!read_file(name, d)) { fprintf(stderr, "nao achei %s\n", name.c_str()); return false; }
        if (d.size() < BAFFA1_UROM_WORDS) d.resize(BAFFA1_UROM_WORDS, 0xFF);
        // A14/A15 em GND: so os primeiros 16K de cada 27512 sao vistos
        urom[i].assign(d.begin(), d.begin() + BAFFA1_UROM_WORDS);
    }
    return true;
}

bool Machine::load_bios(const std::string& file) {
    std::vector<uint8_t> d;
    if (!read_file(file, d)) return false;
    bios.assign(BAFFA1_BIOS_SIZE, 0xFF);
    for (size_t i = 0; i < d.size() && i < BAFFA1_BIOS_SIZE; i++) bios[i] = d[i];
    return true;
}

bool Machine::load_disk(const std::string& file) {
    if (!read_file(file, dev.ide.disk)) return false;
    dev.ide.dirty = false;
    return true;
}

bool Machine::save_disk(const std::string& file) const {
    FILE* f = fopen(file.c_str(), "wb");
    if (!f) return false;
    fwrite(dev.ide.disk.data(), 1, dev.ide.disk.size(), f);
    fclose(f);
    return true;
}

void Machine::power_on() {
    s = State();
    if (opt.random_power_on) {
        // Ao ligar, 74LS377/74LS74 sem reset podem acordar com qualquer valor.
        std::mt19937 rng(opt.seed);
        uint8_t* regs[] = {&s.AL, &s.AH, &s.BL, &s.BH, &s.CL, &s.CH, &s.DL, &s.DH, &s.BPL, &s.BPH,
                           &s.SPL, &s.SPH, &s.SSPL, &s.SSPH, &s.SIL, &s.SIH, &s.DIL, &s.DIH, &s.PCL, &s.PCH,
                           &s.TDRL, &s.TDRH, &s.MARL, &s.MARH, &s.MDRL, &s.MDRH, &s.INT_MASKS,
                           &s.MSWL, &s.GL, &s.GH, &s.IR, &s.PTB, &s.INT_FF};
        for (uint8_t* r : regs) *r = (uint8_t)rng();
        s.U_FLAGS = (uint8_t)(rng() & 0x0F);
        s.U_AD = (uint16_t)(rng() & 0x3FFF);
        for (auto& b : s.W.raw) b = (uint8_t)rng();
    }
    s.W.decode();
    cycle_count = instr_count = 0;
    last_irq_lines = dev.irq_lines();
}

void Machine::set_reset(bool asserted) {
    reset = asserted;
    if (reset) {
        // CLR assincrono dos 74273: pipeline, U_ADDRESS e REG_FLAGS zeram na hora
        for (auto& b : s.W.raw) b = 0;
        s.W.decode();
        s.U_AD = 0;
        s.MSWH = 0;
    }
}

void Machine::warn(const char* fmt, ...) {
    warnings++;
    if (!opt.warn_hazards || warnings > 200) return;
    va_list ap;
    va_start(ap, fmt);
    fprintf(stderr, "[aviso ciclo %llu uAD %04X] ", (unsigned long long)cycle_count, s.U_AD);
    vfprintf(stderr, fmt, ap);
    fputc('\n', stderr);
    if (warnings == 200) fprintf(stderr, "[aviso] limite de 200 avisos atingido; os demais so sao contados\n");
    va_end(ap);
}

void Machine::eval() {
    memory_eval();
    intclk_eval();
    registers_eval_w();
    alu_eval();
    controller_eval();
}

void Machine::rising_edge() {
    const State o = s;
    if (o.W.TYP == 3 && !reset) {             // post-fetch: despacho de um opcode
        instr_count++;
        if (on_instruction) on_instruction(*this);
    }
    controller_rise(o);
    alu_rise(o);
    registers_rise(o);
    if (o.W.PTB_WRT == 0) s.PTB = n.ZBUS;    // PTB (folha 4)
    intclk_rise(o);
}

void Machine::falling_edge() {
    memory_fall();
    controller_fall();
}

void Machine::cycle() {
    // ---- metade alta: palavra atual ativa, redes estabilizam
    intclk_irq_lines();
    eval();

    if (opt.trace_micro) {
        fprintf(opt.trace_out, "%10llu %04X [%02X:%02X] Z=%02X D=%02X%s A=%06X %s\n",
                (unsigned long long)cycle_count, s.U_AD, s.U_AD >> 6, s.U_AD & 0x3F,
                n.ZBUS, n.DATA_BUS, n.DATA_DRIVEN ? "" : "z", n.ADDRESS, s.W.describe().c_str());
    }
    if (n.BUS_RD && s.W.MDR_OUT_EN)
        warn("contencao no DATA_BUS: RD (%06X) e MDR_OUT_EN ao mesmo tempo", n.ADDRESS);

    const uint32_t addr_before = n.ADDRESS;
    const uint16_t pt_before = n.PT_INDEX;

    // ---- subida de BUF_CLK
    rising_edge();
    eval();

    // WR e PAGTBL_RAM_WE seguem ativos ate a proxima descida: o endereco precisa estar parado.
    if (n.BUS_WR && n.ADDRESS != addr_before)
        warn("endereco mudou com WR ativo: %06X -> %06X (escrita espuria possivel)", addr_before, n.ADDRESS);
    if (s.W.PAGTBL_RAM_WE && n.PT_INDEX != pt_before)
        warn("indice da tabela de paginas mudou com WE ativo: %04X -> %04X", pt_before, n.PT_INDEX);

    // ---- pulso de I/O em andamento (RD/WR de um dispositivo)
    Strobe cur = {n.IO_SEL >= 0 && (n.BUS_RD || n.BUS_WR), n.IO_SEL, n.ADDRESS, (bool)n.BUS_RD, (bool)n.BUS_WR, n.DATA_BUS};

    // ---- subida de ~BUF_CLK
    falling_edge();
    eval();

    // O strobe so termina se a palavra nova nao continua o mesmo acesso.
    if (cur.on) pending = cur;
    const bool continues = pending.on && n.IO_SEL == pending.sel && n.ADDRESS == pending.addr &&
                           (bool)n.BUS_RD == pending.rd && (bool)n.BUS_WR == pending.wr;
    if (pending.on && !continues) {
        if (pending.wr) dev.write(pending.sel, pending.addr, pending.data);
        else if (pending.rd) dev.read(pending.sel, pending.addr, true);
        pending.on = false;
    }

    dev.timer.tick();
    dev.uart0.tick();
    dev.uart1.tick();
    cycle_count++;
}

} // namespace baffa1
