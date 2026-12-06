#!/usr/bin/env python3
# Coloca a imagem de 512K do RomWBW nos setores 1024-2047 de uma imagem hd1k do RomWBW
# (area reservada de 1 MB antes da particao), onde a ROM de boot do Baffa-1 a procura.
# uso: mkdisk_romwbw.py hd1k_combo.img RCZ80_baffa1.rom saida.img
import sys, shutil
src, rom, out = sys.argv[1:4]
r = open(rom, 'rb').read()
assert len(r) == 512 * 1024, 'a imagem do RomWBW deve ter 512K'
shutil.copyfile(src, out)
with open(out, 'r+b') as f:
    f.seek(1024 * 512)
    gap = f.read(512 * 1024)
    assert not any(gap), 'setores 1024-2047 nao estao livres nesta imagem'
    f.seek(1024 * 512); f.write(r)
print(out, 'pronto')
