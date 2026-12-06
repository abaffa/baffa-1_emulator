// Baffa-1 schematic-faithful emulator - linha de comando
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "baffa1/machine.h"
#include "console.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

using namespace baffa1;

static void usage() {
    printf(
        "Baffa-1 - emulador fiel ao esquematico (U_ESCAPE_1 %s)\n"
        "uso: baffa1emu [opcoes]\n"
        "  --roms DIR          diretorio com rom0..rom14 (padrao: roms)\n"
        "  --bios ARQ          imagem da BIOS (padrao: bios.obj)\n"
        "  --disk ARQ          imagem do disco IDE (padrao: data.dsk, se existir)\n"
        "  --save-disk         grava o disco ao sair se ele foi alterado\n"
        "  --mkdisk SAIDA ARQ@SETOR [ARQ@SETOR...]  monta uma imagem de disco e sai\n"
        "  --cycles N          para depois de N ciclos de clock\n"
        "  --until TEXTO       para quando a UART0 imprimir TEXTO\n"
        "  --input TEXTO       digita TEXTO na UART0 (aceita \\n e \\r)\n"
        "  --trace-micro       uma linha por micro-ciclo\n"
        "  --trace-instr       uma linha por instrucao\n"
        "  --trace-file ARQ    grava os traces em ARQ (padrao: stderr)\n"
        "  --trace-start N     so liga os traces a partir do ciclo N\n"
        "  --random-power-on   registradores sem reset comecam com lixo\n"
        "  --seed N            semente do --random-power-on\n"
        "  --reset-cycles N    ciclos com RESET pressionado no inicio (padrao 4)\n"
        "  --no-warn           desliga avisos de temporizacao/contencao\n"
        "  --stats             mostra contadores ao sair\n"
        "  --compat-old        perifericos iguais ao emulador antigo (IDE em repouso = 00 e DRQ de 513 bytes), para comparar trilhas\n"
        "Teclas no modo interativo: Ctrl-] sai, Ctrl-R pressiona RESET.\n",
        BAFFA1_ENABLE_U_ESCAPE_1 ? "habilitado" : "desabilitado");
}

static std::string unescape(const char* s) {
    std::string out;
    for (; *s; s++) {
        if (*s == '\\' && s[1]) {
            s++;
            if (*s == 'n') out += '\n';
            else if (*s == 'r') out += '\r';
            else if (*s == 't') out += '\t';
            else out += *s;
        } else out += *s;
    }
    return out;
}

static int mkdisk(int argc, char** argv, int i) {
    if (i >= argc) { usage(); return 1; }
    std::string outname = argv[i++];
    std::vector<uint8_t> disk;
    for (; i < argc; i++) {
        std::string a = argv[i];
        size_t at = a.rfind('@');
        if (at == std::string::npos) { fprintf(stderr, "use ARQ@SETOR: %s\n", a.c_str()); return 1; }
        std::string fn = a.substr(0, at);
        unsigned long sec = strtoul(a.c_str() + at + 1, nullptr, 0);
        FILE* f = fopen(fn.c_str(), "rb");
        if (!f) { fprintf(stderr, "nao abri %s\n", fn.c_str()); return 1; }
        std::vector<uint8_t> d;
        int c;
        while ((c = fgetc(f)) != EOF) d.push_back((uint8_t)c);
        fclose(f);
        size_t off = sec * 512;
        if (disk.size() < off + d.size()) disk.resize(((off + d.size() + 511) / 512) * 512, 0);
        memcpy(disk.data() + off, d.data(), d.size());
        printf("%s -> setor %lu (%zu bytes)\n", fn.c_str(), sec, d.size());
    }
    FILE* f = fopen(outname.c_str(), "wb");
    if (!f) return 1;
    fwrite(disk.data(), 1, disk.size(), f);
    fclose(f);
    printf("%s: %zu setores\n", outname.c_str(), disk.size() / 512);
    return 0;
}

int main(int argc, char** argv) {
    std::string roms = "roms", biosf = "bios.obj", diskf = "data.dsk", until, input, tracef;
    unsigned long long max_cycles = 0, reset_cycles = 4, trace_start = 0;
    bool save_disk = false, stats = false, disk_given = false;
    Machine m;

    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto next = [&]() -> const char* {
            if (i + 1 >= argc) { usage(); exit(1); }
            return argv[++i];
        };
        if (a == "--roms") roms = next();
        else if (a == "--bios") biosf = next();
        else if (a == "--disk") { diskf = next(); disk_given = true; }
        else if (a == "--save-disk") save_disk = true;
        else if (a == "--mkdisk") return mkdisk(argc, argv, i + 1);
        else if (a == "--cycles") max_cycles = strtoull(next(), nullptr, 0);
        else if (a == "--until") until = unescape(next());
        else if (a == "--input") input = unescape(next());
        else if (a == "--trace-micro") m.opt.trace_micro = true;
        else if (a == "--trace-instr") m.opt.trace_instr = true;
        else if (a == "--trace-file") tracef = next();
        else if (a == "--trace-start") trace_start = strtoull(next(), nullptr, 0);
        else if (a == "--random-power-on") m.opt.random_power_on = true;
        else if (a == "--seed") m.opt.seed = (unsigned)strtoul(next(), nullptr, 0);
        else if (a == "--reset-cycles") reset_cycles = strtoull(next(), nullptr, 0);
        else if (a == "--no-warn") m.opt.warn_hazards = false;
        else if (a == "--stats") stats = true;
        else if (a == "--compat-old") { m.dev.ide.idle = 0x00; m.dev.ide.status = 0x00; m.dev.ide.extra = 1; }
        else if (a == "-h" || a == "--help") { usage(); return 0; }
        else { fprintf(stderr, "opcao desconhecida: %s\n", a.c_str()); usage(); return 1; }
    }

    if (!tracef.empty()) {
        m.opt.trace_out = fopen(tracef.c_str(), "w");
        if (!m.opt.trace_out) { perror(tracef.c_str()); return 1; }
    }
    if (!m.load_microcode(roms)) return 1;
    if (!m.load_bios(biosf)) { fprintf(stderr, "nao abri a BIOS %s\n", biosf.c_str()); return 1; }
    if (!m.load_disk(diskf) && disk_given) { fprintf(stderr, "nao abri o disco %s\n", diskf.c_str()); return 1; }

    std::string out_tail;
    bool stop = false;
    m.dev.uart0.tx = [&](uint8_t c) {
        fputc(c, stdout);
        fflush(stdout);
        if (!until.empty()) {
            out_tail += (char)c;
            if (out_tail.size() > until.size() * 4 + 64) out_tail.erase(0, out_tail.size() - until.size() * 2);
            if (out_tail.find(until) != std::string::npos) stop = true;
        }
    };
    for (char c : input) m.dev.uart0.rx.push_back((uint8_t)c);

    if (m.opt.trace_instr) {
        m.on_instruction = [](Machine& mm) {
            const State& s = mm.s;
            fprintf(mm.opt.trace_out,
                    "%10llu PC=%04X IR=%02X A=%02X%02X B=%02X%02X C=%02X%02X D=%02X%02X G=%02X%02X "
                    "SP=%02X%02X BP=%02X%02X SI=%02X%02X DI=%02X%02X MSW=%02X%02X\n",
                    (unsigned long long)mm.cycles(), s.pc(), s.IR, s.AH, s.AL, s.BH, s.BL, s.CH, s.CL,
                    s.DH, s.DL, s.GH, s.GL, s.SPH, s.SPL, s.BPH, s.BPL, s.SIH, s.SIL, s.DIH, s.DIL,
                    s.MSWH, s.MSWL);
        };
    }

    const bool want_micro = m.opt.trace_micro, want_instr = m.opt.trace_instr;
    if (trace_start) { m.opt.trace_micro = false; m.opt.trace_instr = false; }
    auto instr_hook = m.on_instruction;
    if (trace_start) m.on_instruction = nullptr;

    m.power_on();
    m.set_reset(true);
    for (unsigned long long k = 0; k < reset_cycles; k++) m.cycle();
    m.set_reset(false);

    const bool interactive = input.empty() && until.empty() && console::is_tty();
    if (interactive) console::raw_on();
    auto t0 = std::chrono::steady_clock::now();

    while (!stop && (max_cycles == 0 || m.cycles() < max_cycles)) {
        if (trace_start && m.cycles() == trace_start) {
            m.opt.trace_micro = want_micro;
            m.opt.trace_instr = want_instr;
            m.on_instruction = instr_hook;
        }
        m.cycle();
        if (interactive && (m.cycles() & 0x3FF) == 0) {
            int k = console::poll_key();
            if (k == 0x1D) break;                          // Ctrl-]
            if (k == 0x12) {                               // Ctrl-R
                m.set_reset(true);
                for (int r = 0; r < 4; r++) m.cycle();
                m.set_reset(false);
            } else if (k >= 0) {
                m.dev.uart0.rx.push_back((uint8_t)(k == '\n' ? '\r' : k));
            }
        }
    }
    if (interactive) console::raw_off();

    double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    if (save_disk && m.dev.ide.dirty) m.save_disk(diskf);
    if (stats) {
        fprintf(stderr, "\n[stats] %llu ciclos, %llu instrucoes, %.2f s, %.2f MHz efetivos, %llu avisos\n",
                (unsigned long long)m.cycles(), (unsigned long long)m.instructions(), secs,
                secs > 0 ? m.cycles() / secs / 1e6 : 0.0, (unsigned long long)m.warnings);
    }
    if (m.opt.trace_out && m.opt.trace_out != stderr) fclose(m.opt.trace_out);
    return 0;
}
