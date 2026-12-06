#!/bin/sh
# Rebuilds the 8080 microcode, the boot ROM, the CCP/BDOS, the BIOS and the CP/M disk.
set -e
cd "$(dirname "$0")"
mkdir -p build roms
python3 tools/gen8080.py roms
python3 tools/mkdesc.py 8080 roms
python3 tools/asm8080.py src/boot.asm build/boot.rom --range 0000-7FFF -l build/boot.lst
python3 tools/asm8080.py cpm22/ccp.asm build/ccp.bin -D origin=0D400h -D noserial=1 -D noserialize=1 --range D400-DBFF -l build/ccp.lst
python3 tools/asm8080.py cpm22/bdos.asm build/bdos.bin -D origin=0DC00h -D noserial=1 -D noserialize=1 --range DC00-E9FF -l build/bdos.lst
python3 tools/asm8080.py src/bios.asm build/bios.full -l build/bios.lst >/dev/null
END=$(awk '$1=="BIOSEND"{print $2}' build/bios.lst)
LAST=$(printf '%04X' $((0x$END - 1)))
python3 tools/asm8080.py src/bios.asm build/bios.bin --range EA00-$LAST -l build/bios.lst
python3 tools/mkdisk.py build/cpm.dsk build/ccp.bin build/bdos.bin build/bios.bin disk/*
# ROMs de teste (um .COM em 0100h, sem disco)
for t in TST8080 8080PRE CPUTEST 8080EXM; do
    [ -f disk/$t.COM ] && python3 tools/mktestrom.py src/testrom.asm disk/$t.COM build/$t.rom
done
rm -f build/bios.full
