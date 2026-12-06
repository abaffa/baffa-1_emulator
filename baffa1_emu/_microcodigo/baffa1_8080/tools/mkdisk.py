#!/usr/bin/env python3
# Monta a imagem IDE do CP/M 2.2 para o Baffa-1 (8080).
#   trilha 0 (LBA 0-15): CCP + BDOS + BIOS
#   trilhas 1-511: sistema de arquivos (blocos de 2 KB, 512 entradas)
# uso: mkdisk.py saida.dsk ccp.bin bdos.bin bios.bin [arquivo ...]
#      mkdisk.py --list imagem.dsk        (lista o diretorio)
#      mkdisk.py --get imagem.dsk NOME.EXT destino
import sys, os

SPT, BLS, DSM, DRM, OFF = 64, 2048, 2043, 511, 1
TRACK = SPT * 128
SIZE = 512 * TRACK
DIRBLK = (DRM + 1) * 32 // BLS

def boff(b):
    return OFF * TRACK + b * BLS

def cpm_name(path):
    base = os.path.basename(path).upper()
    n, _, e = base.partition('.')
    return n[:8].ljust(8).encode(), e[:3].ljust(3).encode()

def build(out, ccp, bdos, bios, files):
    img = bytearray(SIZE)
    sysimg = open(ccp, 'rb').read() + open(bdos, 'rb').read()
    assert len(sysimg) == 0x1600
    bi = open(bios, 'rb').read()
    sysimg += bi
    assert len(sysimg) <= TRACK, 'sistema maior que a trilha 0'
    img[:len(sysimg)] = sysimg
    d0 = boff(0)
    img[d0:d0 + (DRM + 1) * 32] = b'\xe5' * ((DRM + 1) * 32)
    nb = DIRBLK; ent = 0
    for f in files:
        data = open(f, 'rb').read()
        if len(data) % 128:
            pad = 0x1A if not f.upper().endswith('.COM') else 0
            data += bytes([pad]) * (128 - len(data) % 128)
        name, ext = cpm_name(f)
        recs = len(data) // 128
        extents = max(1, (recs + 127) // 128)
        for x in range(extents):
            chunk = data[x * 16384:(x + 1) * 16384]
            rc = len(chunk) // 128
            blocks = []
            for k in range(0, len(chunk), BLS):
                assert nb <= DSM, 'disco cheio'
                img[boff(nb):boff(nb) + len(chunk[k:k + BLS])] = chunk[k:k + BLS]
                blocks.append(nb); nb += 1
            e = bytearray(32)
            e[0] = 0; e[1:9] = name; e[9:12] = ext
            e[12] = x & 0x1F; e[13] = 0; e[14] = x >> 5; e[15] = rc
            for i, b in enumerate(blocks):
                e[16 + 2 * i] = b & 255; e[17 + 2 * i] = b >> 8
            assert ent <= DRM
            img[d0 + ent * 32:d0 + ent * 32 + 32] = e
            ent += 1
    open(out, 'wb').write(img)
    print('%s: %d arquivos, %d blocos usados, sistema %d bytes' % (out, len(files), nb, len(sysimg)))

def entries(img):
    d0 = boff(0)
    for i in range(DRM + 1):
        e = img[d0 + i * 32:d0 + i * 32 + 32]
        if e[0] != 0xE5: yield e

def listdir(path):
    img = open(path, 'rb').read()
    files = {}
    for e in entries(img):
        n = (e[1:9].decode('latin1').rstrip() + '.' + e[9:12].decode('latin1').rstrip()).rstrip('.')
        n = ''.join(chr(ord(c) & 0x7F) for c in n)
        files.setdefault((e[0], n), []).append(e)
    for (u, n), es in sorted(files.items()):
        recs = sum(x[15] for x in es)
        print('%d:%-12s %6d bytes' % (u, n, recs * 128))
    return files

def getfile(path, name, dst):
    img = open(path, 'rb').read()
    es = [e for e in entries(img) if e[0] == 0 and
          (e[1:9].decode().rstrip() + '.' + e[9:12].decode().rstrip()).rstrip('.') == name.upper()]
    es.sort(key=lambda e: e[14] * 32 + e[12])
    data = b''
    for e in es:
        rc = e[15]; got = b''
        for i in range(8):
            b = e[16 + 2 * i] | e[17 + 2 * i] << 8
            if b: got += img[boff(b):boff(b) + BLS]
        data += got[:rc * 128]
    open(dst, 'wb').write(data)
    print('%s: %d bytes' % (dst, len(data)))

if __name__ == '__main__':
    if sys.argv[1] == '--list': listdir(sys.argv[2])
    elif sys.argv[1] == '--get': getfile(sys.argv[2], sys.argv[3], sys.argv[4])
    else: build(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
