# Baffa-1 — emulador fiel ao esquemático

Emulador do Baffa-1 (CPU microprogramada em TTL, derivada do Sol-1) escrito a partir das 6 folhas do esquemático. Cada placa é um módulo, cada registrador é um CI do desenho e o tempo avança por bordas de clock, não por funções em ordem fixa.

Ele roda a BIOS, o boot loader e o kernel do Sol-1 até o prompt `%`, com paginação, interrupções e modo protegido.

## Compilar e rodar

```sh
make                 # build/baffa1emu  (U_ESCAPE_1 desabilitado, como na placa montada)
make test            # 74181 exaustivo + boot completo
make disk            # monta sw/data.dsk: boot.obj no setor 0, kernel.obj a partir do setor 1
./build/baffa1emu --bios sw/bios.obj --disk sw/data.dsk
```

GCC/MinGW ou MSVC, C++17, sem dependências. No modo interativo o teclado vai para a UART0; **Ctrl-]** sai e **Ctrl-R** aperta o RESET.

Opções úteis:

| Opção | Efeito |
| --- | --- |
| `--roms DIR` | diretório com `rom0`..`rom14` (padrão `roms`) |
| `--trace-micro` / `--trace-instr` | uma linha por micro-ciclo / por instrução |
| `--trace-start N`, `--trace-file ARQ` | liga o trace a partir do ciclo N, grava em arquivo |
| `--until TEXTO`, `--input TEXTO`, `--cycles N` | execução roteirizada |
| `--random-power-on --seed N` | registradores sem reset começam com lixo, como ao ligar a placa |
| `--compat-old` | periféricos iguais ao emulador antigo, para comparar trilhas |
| `--no-warn`, `--stats` | avisos de temporização; contadores ao sair |

## U_ESCAPE_1

No desenho, `U_ESCAPE_1` (ROM10 bit 7) entra no bit 5 do micro-endereço no post-fetch (`IC_SEQ_03`, pino 11). Na placa montada esse fio não existe. Por isso o padrão é:

```c
#define BAFFA1_ENABLE_U_ESCAPE_1 0   // include/baffa1/config.h
```

`make ESCAPE1=1` gera `build-esc1/baffa1emu` com o fio ligado. Com o microcódigo atual a máquina trava na primeira instrução: o post-fetch tem ROM10 bit 7 = 1, então o opcode 0x19 vai para 0x660, uma palavra vazia.

## Organização

| Arquivo | Folha | Conteúdo |
| --- | --- | --- |
| `src/controller_board.cpp` | 1 | U_ADDRESS, somador 74LS283, mux 74S153 (offset/branch/fetch/trap/IR), pipeline, IR |
| `src/alu_board.cpp` | 2 | X/Y, Cn, 74S181 ×2, shifter, ZF/OF, U_FLAGS, MSW_H, MSW_L, G, mux de condição |
| `src/register_board.cpp` | 3 | mux W de 32 fontes, K, registradores 74LS377, SSP, MAR←PC/ZBUS, MDR←ZBUS/DATA |
| `src/memory_board.cpp` | 4 | tabela de páginas, endereço físico de 22 bits, BIOS, RAM baixa, 4 MB, I/O, DATA_BUS |
| `src/intclk_board.cpp` | 5 | 74LS74 por borda, INT_STATUS_REG, máscaras, 74LS148, INT_CODE_REG |
| `src/microword.cpp` | 1 | mapa dos 120 bits (IC_RO01..15) |
| `src/machine.cpp` | — | escalonador: subida de BUF_CLK, descida (~BUF_CLK), strobes |
| `src/devices.cpp` | — | UART 16550, IDE, RTC M48T02, timer |

**Ciclo.** Na subida de BUF_CLK todos os registradores amostram as redes ao mesmo tempo (o código lê de uma cópia do estado e grava no novo). Na descida terminam os pulsos de RD/WR/WE e o pipeline carrega `ROM[U_AD]`. A condição de branch usa as saídas dos registradores de flags, ou seja, os valores da palavra anterior, como no hardware.

## Onde o emulador segue o desenho (e o antigo não)

| Tema | Comportamento aqui |
| --- | --- |
| Reset | Zera pipeline, U_ADDRESS e MSW_H. Com a palavra zerada todos os `*_WRT` ficam ativos, então os 74LS377 (inclusive MSW_L, PTB, máscaras) carregam o ZBUS durante o reset |
| MSW_H bits 12–15 | Recebem ZBUS4–7 sempre que STATUS_WRT está inativo (seleção do IC_FLAGS5) |
| Condição de branch | Usa U_FLAGS/MSW_H registrados, não os recém-calculados |
| Y da ALU | `ALU_B_SRC2 ? K : IMM` (IC_YBUS1/2) |
| PAGE_TABLE_ADDR_SRC | `FORCE_USER_PTB OR CPU_MODE` (IC_OR_1C é 74LS32; o antigo usava XOR) |
| I/O | Decodificado só por A0–A15 (nota pendente do desenho sobre AD16–AD21) |
| IC_CMP2 D6/D7 | Abertos: leem 1 |
| Interrupções | Por borda de subida nos 74LS74; ACK e CLEAR_ALL_INTS limpam de forma assíncrona |
| DATA_BUS sem driver | 0x00 (pull-down de 1 kΩ) |
| Strobes de I/O | Um acesso que se estende por várias micro-instruções é um único pulso |

## Avisos de temporização

O emulador avisa (stderr) quando encontra os riscos levantados na análise: RD junto com MDR_OUT_EN, endereço mudando com WR ativo, índice da tabela de páginas mudando com WE ativo, escrita com DATA_BUS solto. O boot completo não gera nenhum aviso.

## Validação

- **74181:** o modelo bate com o circuito porta a porta do datasheet em 4.194.304 combinações (dois chips em cascata).
- **Boot:** BIOS → boot loader → kernel em 2.047.658 ciclos, também com `--random-power-on` em várias sementes.
- **Comparação com o emulador antigo:** com `--compat-old`, as trilhas de PC, IR, A, B, C, D, SP e MSW_L são idênticas nas 732.019 instruções do boot.
- **U_ESCAPE_1:** com o fio ligado, trava no primeiro opcode, como previsto.

## Observação sobre o software em `sw/`

O kernel do Sol-1 lança o shell com `push byte %00000100` + `sysret`. Isso põe a CPU em modo usuário com MSWL_PAGING_EN = 0, e o `IC_PAGSEL` usa só esse bit. O processo passa então a executar a BIOS no endereço físico 0, cai no opcode 0x00 e a máquina reinicia. O emulador antigo faz o mesmo com esta imagem. Ou o kernel precisa empilhar `%00001100`, ou a placa usa outra versão do kernel.

## Limitações

- Não há modelo analógico: metastabilidade e atrasos de porta não são simulados (só os avisos acima).
- Timer 8253 simplificado; UART sem FIFO e sem overrun (o host entrega um byte por tempo de caractere).
- Painel só como estrutura de chaves (`Panel`), sem interface gráfica.
