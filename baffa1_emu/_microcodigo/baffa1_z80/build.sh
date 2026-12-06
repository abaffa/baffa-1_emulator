#!/bin/sh
# Baffa-1 com microcodigo Z80 + RomWBW
#   ROMWBW=<diretorio do RomWBW ja compilado com a config RCZ80_baffa1>  (opcional)
set -e
cd "$(dirname "$0")"
mkdir -p build roms
python3 tools/genz80.py roms
python3 tools/mkdesc.py z80 roms
python3 tools/asm8080.py src/boot.asm build/boot.rom --range 0000-7FFF -l build/boot.lst
if [ -n "$ROMWBW" ]; then
    cp "$ROMWBW/Binary/RCZ80_baffa1.rom" romwbw/
    python3 tools/mkdisk_romwbw.py "$ROMWBW/Binary/hd1k_combo.img" romwbw/RCZ80_baffa1.rom build/romwbw.img
fi
# testes de CPU sem disco (ZEXDOC e teste diferencial)
[ -f disk/zexdoc.com ] && python3 tools/mktestrom.py src/testrom.asm disk/zexdoc.com build/zexdoc.rom
python3 tools/difftest.py gerar build/dt 1
echo ok
