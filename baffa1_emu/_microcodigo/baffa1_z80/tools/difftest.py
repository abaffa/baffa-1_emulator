#!/usr/bin/env python3
# Teste diferencial do microcodigo Z80: gera imagens de 32 KB que executam milhares de
# instrucoes com registradores aleatorios e imprimem IY IX HL DE BC AF e um checksum da
# memoria de rascunho depois de cada uma. A mesma imagem roda no Baffa-1 (baffa1emu) e no
# emulador de referencia (z80emu); as saidas sao comparadas com F mascarado (X/Y ignorados).
# uso: difftest.py gerar DIR [semente]   -> DIR/t000.rom ...
#      difftest.py comparar SAIDA_BAFFA SAIDA_REF LISTA
import sys, os, random

SAVE, SETREGS, DUMP, PHEX, PUTC, TESTS = 0x0300, 0x0200, 0x0220, 0x0280, 0x02A0, 0x0400
SCR_LO, SCR_HI = 0x5FC0, 0x6140            # rascunho (checksum)
LIMIT = 0x5E00

def w(v): return [v & 255, (v >> 8) & 255]

def framework():
    img = bytearray(32768)
    p = [0x31] + w(0x7D00) + [0xC3] + w(TESTS)            # LD SP,7D00 ; JP tests
    img[0:len(p)] = p
    s = [0xED, 0x73] + w(SAVE) + [0xF9, 0xDD, 0xE1, 0xFD, 0xE1, 0xF1, 0xC1, 0xD1, 0xE1, 0xED, 0x7B] + w(SAVE) + [0xC9]
    img[SETREGS:SETREGS + len(s)] = s
    d = [0xF5, 0xC5, 0xD5, 0xE5, 0xDD, 0xE5, 0xFD, 0xE5,          # push AF BC DE HL IX IY
         0x21, 0, 0, 0x39,                                        # LD HL,0 ; ADD HL,SP
         0x06, 6]                                                 # LD B,6
    loop = DUMP + len(d)
    d += [0x23, 0x7E, 0xCD] + w(PHEX) + [0x2B, 0x7E, 0xCD] + w(PHEX) + [0x23, 0x23,
          0x3E, 0x20, 0xCD] + w(PUTC) + [0x05, 0xC2] + w(loop)
    d += [0x21] + w(SCR_LO) + [0x01] + w(SCR_HI - SCR_LO) + [0x16, 0, 0x1E, 0]
    ck = DUMP + len(d)
    d += [0x7E, 0x82, 0x57, 0x7E, 0xAB, 0x5F, 0x23, 0x0B, 0x78, 0xB1, 0xC2] + w(ck)
    d += [0x7A, 0xCD] + w(PHEX) + [0x7B, 0xCD] + w(PHEX)
    d += [0x3E, 13, 0xCD] + w(PUTC) + [0x3E, 10, 0xCD] + w(PUTC)
    d += [0x21, 12, 0, 0x39, 0xF9, 0xC9]                       # LD HL,12 ; ADD HL,SP ; LD SP,HL ; RET
    assert DUMP + len(d) <= PHEX
    img[DUMP:DUMP + len(d)] = d
    nib = PHEX + 9
    h = [0xF5, 0x0F, 0x0F, 0x0F, 0x0F, 0xCD] + w(nib) + [0xF1]
    h += [0xE6, 0x0F, 0xC6, 0x30, 0xFE, 0x3A, 0xDA] + w(PUTC) + [0xC6, 0x07, 0xC3] + w(PUTC)
    assert PHEX + len(h) <= PUTC
    img[PHEX:PHEX + len(h)] = h
    u = [0xF5, 0xDB, 0x85, 0xE6, 0x20, 0xCA] + w(PUTC + 1) + [0xF1, 0xD3, 0x80, 0xC9]
    img[PUTC:PUTC + len(u)] = u
    for a in range(SCR_LO, SCR_HI):
        img[a] = (a * 37 + 11) & 255
    return img

def scr(rng, span=0x100):
    return 0x6000 + rng.randrange(span)

# ---------------------------------------------------------------- casos de teste
def cases(rng):
    out = []      # (nome, bytes, regs dict override)
    main_excl = {0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0x31, 0x33, 0x3B, 0x76, 0xCB, 0xDD, 0xED, 0xFD,
                 0xD3, 0xDB, 0xE9, 0xF9, 0xD9, 0x08}
    for op in range(0x100):
        if op >= 0xC0 and (op & 7) in (0, 1, 2, 3, 4, 5, 7) and op not in (0xE3, 0xEB, 0xF3, 0xFB):
            continue
        if op in main_excl: continue
        out.append(('%02X' % op, [op], 'main'))
    for op in range(0x100):
        out.append(('CB %02X' % op, [0xCB, op], 'main'))
    ed_ok = []
    for op in range(0x40, 0x80):
        lo = op & 7
        if lo in (0, 1, 5): continue                      # I/O, RETN/RETI
        if op in (0x4F, 0x5F, 0x7B): continue             # R, LD SP,(nn)
        ed_ok.append(op)
    ed_ok += [0xA0, 0xA1, 0xA8, 0xA9, 0xB0, 0xB1, 0xB8, 0xB9, 0x00, 0x77, 0xC0]
    for op in ed_ok:
        out.append(('ED %02X' % op, [0xED, op], 'ed'))
    for pre in (0xDD, 0xFD):
        for op in range(0x100):
            if op >= 0xC0 and op not in (0xE3, 0xEB, 0xF3, 0xFB) and not ((op & 7) == 6): continue
            if op in main_excl and op not in (0xCB,): continue
            if op == 0xCB: continue
            out.append(('%02X %02X' % (pre, op), [pre, op], 'idx'))
        for op in range(0x100):
            if op & 7 != 6: continue
            out.append(('%02X CB %02X' % (pre, op), [pre, 0xCB, None, op], 'idx'))
    return out

def operands(rng, name, bts):
    """completa imediatos/deslocamentos e escolhe os registradores"""
    regs = {k: rng.randrange(0x10000) for k in ('AF', 'BC', 'DE', 'HL', 'IX', 'IY')}
    regs['HL'] = scr(rng); regs['BC'] = scr(rng); regs['DE'] = scr(rng)
    regs['IX'] = 0x6000 + rng.randrange(0x40, 0xC0); regs['IY'] = 0x6000 + rng.randrange(0x40, 0xC0)
    b = list(bts)
    for i, x in enumerate(b):
        if x is None: b[i] = rng.randrange(256)
    op = b[-1] if b[0] not in (0xCB, 0xED, 0xDD, 0xFD) else b[1]
    pre = b[0]
    # imediatos
    if pre in (0xDD, 0xFD) and b[1] != 0xCB:
        core = b[1]
        if core in (0x34, 0x35) or (core & 0xC7) in (0x46,) or (0x70 <= core <= 0x77 and core != 0x76) \
           or (0x80 <= core <= 0xBF and core & 7 == 6) or core == 0x36:
            b.append(rng.randrange(256))                       # d
            if core == 0x36: b.append(rng.randrange(256))
            return b, regs
        core_imm = imm_len(core)
        b += imm_bytes(rng, core, core_imm)
        return b, regs
    if pre in (0xDD, 0xFD):                                    # DD CB d op: d already random
        return b, regs
    if pre == 0xED:
        core = b[1]
        if core in (0x43, 0x53, 0x63, 0x73, 0x4B, 0x5B, 0x6B):
            b += w(scr(rng, 0xFE))
        if core in (0xB0, 0xB1, 0xB8, 0xB9, 0xA0, 0xA1, 0xA8, 0xA9):
            regs['BC'] = rng.randrange(1, 7) if core >= 0xB0 else rng.randrange(0, 3)
            regs['HL'] = 0x6000 + rng.randrange(8, 0xF0); regs['DE'] = 0x6000 + rng.randrange(8, 0xF0)
        return b, regs
    if pre == 0xCB:
        return b, regs
    b += imm_bytes(rng, op, imm_len(op))
    return b, regs

def imm_len(op):
    if op in (0x01, 0x11, 0x21, 0x22, 0x2A, 0x32, 0x3A): return 2
    if op & 0xC7 == 0x06 or op in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE): return 1
    return 0

def imm_bytes(rng, op, n):
    if n == 0: return []
    if op in (0x22, 0x2A, 0x32, 0x3A): return w(scr(rng, 0xFE))
    if n == 1: return [rng.randrange(256)]
    return w(rng.randrange(0x10000))

def generate(d, seed=1, reps=3):
    os.makedirs(d, exist_ok=True)
    rng = random.Random(seed)
    allc = []
    for c in cases(rng):
        for _ in range(reps): allc.append(c)
    files = []; lst = []
    k = 0
    while allc:
        img = framework(); a = TESTS; names = []
        while allc and a < LIMIT - 40:
            name, bts, kind = allc.pop(0)
            b, regs = operands(rng, name, bts)
            tbl = []
            for r in ('IX', 'IY', 'AF', 'BC', 'DE', 'HL'): tbl += w(regs[r])
            code = [0xC3] + w(a + 3 + len(tbl)) + tbl
            tb = a + 3
            code += [0x21] + w(tb) + [0xCD] + w(SETREGS) + b + [0xCD] + w(DUMP)
            img[a:a + len(code)] = code; a += len(code)
            names.append('%s  [%s]' % (name, ' '.join('%02X' % x for x in b)))
        img[a:a + 6] = bytes([0x3E, 0x23, 0xCD] + w(PUTC) + [0x76])   # '#' ; HALT
        fn = os.path.join(d, 't%03d.rom' % k)
        open(fn, 'wb').write(img); files.append(fn)
        open(os.path.join(d, 't%03d.lst' % k), 'w').write('\n'.join(names) + '\n')
        k += 1
    print(len(files), 'imagens')

def compare(fa, fb, flist):
    A = [l for l in open(fa, errors='replace').read().split('\n') if len(l.split()) == 7]
    B = [l for l in open(fb, errors='replace').read().split('\n') if len(l.split()) == 7]
    names = open(flist).read().split('\n')
    bad = 0
    for i, (x, y) in enumerate(zip(A, B)):
        xs, ys = x.split(), y.split()
        xf = int(xs[5], 16) & 0xFFD7; yf = int(ys[5], 16) & 0xFFD7
        if xs[:5] != ys[:5] or xf != yf or xs[6] != ys[6]:
            bad += 1
            if bad <= 60:
                print('%-26s baffa: %s\n%-26s ref:   %s' % (names[i], x, '', y))
    print('%d linhas, baffa %d, ref %d, diferencas %d' % (min(len(A), len(B)), len(A), len(B), bad))

if __name__ == '__main__':
    if sys.argv[1] == 'gerar': generate(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    else: compare(sys.argv[2], sys.argv[3], sys.argv[4])
