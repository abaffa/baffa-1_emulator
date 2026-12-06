#!/usr/bin/env python3
# Regera o arquivo "rom" de descricao do microcodigo ORIGINAL do Baffa-1 (versao corrigida).
# Para cada micro-palavra usada: cabecalho, decodificacao da palavra (sempre fiel as ROMs)
# e, em seguida, o texto escrito a mao no arquivo "rom" original, como comentario ("; ").
# Gera tambem rom.txt, a mesma descricao sem o limite de 255 bytes.
# Uso: mkdesc_orig.py <pasta_roms_corrigidas> <rom_desc_texto_original>
# (o texto original e o arquivo "rom" que acompanha as ROMs corrigidas, ja ajustado pelo patch_roms.py)
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mkdesc import decode

BLANK = bytes.fromhex('0000c000000000f08fffff47c00000')

def cstr(b):
    t = b.split(b'\0')[0].decode('latin-1')
    return [l.rstrip() for l in t.replace('\r\n', '\n').replace('\r', '\n').split('\n')]

def main(rdir, desc_path):
    R = [open(os.path.join(rdir, 'rom%d' % i), 'rb').read() for i in range(15)]
    old = open(desc_path, 'rb').read()
    names = [' '.join(l for l in cstr(old[0x400000 + op * 256:0x400000 + op * 256 + 256]) if l)
             for op in range(256)]
    out = bytearray(16384 * 256 + 256 * 256)
    txt = []; used = 0
    for a in range(16384):
        w = bytes(R[i][a] for i in range(15))
        orig = [l for l in cstr(old[a * 256:a * 256 + 256])]
        while orig and not orig[-1]: orig.pop()
        if w == BLANK and not any(orig):
            continue
        used += 1
        op, cyc = a >> 6, a & 63
        head = '[%02X %s #%d]' % (op, names[op] or '?', cyc)
        dec = decode(w, a) if w != BLANK else ['(palavra vazia)']
        com = ['; ' + l if l else ';' for l in orig]
        full = [head] + dec + com
        txt.append('%04X ' % a + '\n     '.join(full))
        # versao de 255 bytes: cabecalho + decodificacao + quanto couber do texto original
        lines = [head] + dec
        for c in com:
            t = '\r\n'.join(lines + [c]).encode('latin-1')
            if len(t) > 255:
                break
            lines.append(c)
        t = '\r\n'.join(lines).encode('latin-1')[:255]
        out[a * 256:a * 256 + len(t)] = t
    for op in range(256):
        t = names[op].encode('latin-1')[:255]
        out[0x400000 + op * 256:0x400000 + op * 256 + len(t)] = t
    open(os.path.join(rdir, 'rom'), 'wb').write(out)
    with open(os.path.join(rdir, 'rom.txt'), 'w', encoding='latin-1') as f:
        f.write('Microcodigo original do Baffa-1 (versao corrigida): descricao de cada passo\n')
        f.write('endereco = IR*64 + ciclo; decodificacao das ROMs seguida do texto original (; ...)\n\n')
        f.write('\n\n'.join(txt) + '\n')
        f.write('\nNomes dos opcodes\n' + ''.join('%02X  %s\n' % (op, names[op]) for op in range(256)))
    print('rom: %d passos descritos' % used)

if __name__ == '__main__':
    main(*sys.argv[1:3])
