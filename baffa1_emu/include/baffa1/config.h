// Baffa-1 schematic-faithful emulator
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
//
// Opcoes de compilacao. Todas podem ser sobrescritas com -D na linha do compilador.
#pragma once

// ---------------------------------------------------------------------------
// U_ESCAPE_1 (ROM10 bit 7)
//
// No esquematico (Controller Board, IC_SEQ_03 pino 11 / 2C1) o sinal U_ESCAPE_1
// entra no bit 5 do micro-endereco quando o proximo endereco vem do IR
// (post-fetch): U_AD = IR*64 + U_ESCAPE_1*32 + U_ESCAPE_0*16.
//
// Na placa montada esse fio NAO esta ligado (era uma ideia). Por isso o padrao
// e 0: o pino 2C1 e tratado como GND e o bit 5 vale sempre 0 no post-fetch.
// Com 1, o emulador segue o desenho literalmente. Atencao: o microcodigo atual
// grava ROM10 bit 7 = 1 nas palavras de post-fetch, entao com 1 os opcodes
// passam a ser despachados para IR*64 + 0x20.
// ---------------------------------------------------------------------------
#ifndef BAFFA1_ENABLE_U_ESCAPE_1
#define BAFFA1_ENABLE_U_ESCAPE_1 0
#endif

// Tamanhos fisicos (iguais ao esquematico)
#define BAFFA1_UROM_WORDS      16384      // 27512 com A14/A15 em GND -> 16K usados
#define BAFFA1_UROM_COUNT      15         // ROM0..ROM14 (0..9, A..E na folha)
#define BAFFA1_BIOS_SIZE       32768      // 27512 com A15 em GND -> 32K usados
#define BAFFA1_LOWMEM_SIZE     32768      // CY62256
#define BAFFA1_HIGHMEM_CHIPS   8          // AS6C4008 x 8
#define BAFFA1_HIGHMEM_CHIP    524288     // 512K cada -> 4 MB
#define BAFFA1_PAGETABLE_SIZE  8192       // CY62256 com A13/A14 em GND -> 8K entradas
