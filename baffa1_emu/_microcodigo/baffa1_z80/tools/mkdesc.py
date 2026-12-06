#!/usr/bin/env python3
# Gera o arquivo "rom" de descricao do microcodigo, no formato do baffa-1_emulator:
#   16384 entradas de 256 bytes (endereco de microcodigo = IR*64 + passo), texto terminado em 0,
#   seguidas de 256 entradas de 256 bytes com o nome de cada opcode (offset 0x400000).
# Uso: mkdesc.py {8080|z80} <pasta_roms_saida>
# Os nomes nao usam '|': no editor de microcodigo (baffa1_mce) '|' separa a instrucao com escape FD.
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import uasm

INV = lambda d: {v: k for k, v in d.items()}
XNAME = INV(uasm.XSRC); YNAME = INV(uasm.YSRC); CNAME = INV(uasm.COND)
ZFN = INV(uasm.ZF_SRC); CFN = INV(uasm.CF_SRC); SFN = INV(uasm.SF_SRC); OFN = INV(uasm.OF_SRC)
UZN = INV(uasm.UZF); UCN = INV(uasm.UCF); SHN = INV(uasm.SHIN)
OPN = {v: k for k, v in uasm.OPS.items()}
EXPR = {'PASSX': 'X', 'PASSY': 'Y', 'AND': 'X & Y', 'OR': 'X | Y', 'XOR': 'X ^ Y', 'XNOR': '~(X ^ Y)',
        'NOTX': '~X', 'ANDNX': '~X & Y', 'ZERO': '0', 'ADD': 'X + Y', 'ADC': 'X + Y + CF',
        'ADCU': 'X + Y + uCF', 'SUB': 'X - Y', 'SBB': 'X - Y - CF', 'SBBU': 'X - Y - uCF',
        'INC': 'X + 1', 'ADDU': 'X + uCF', 'DEC': 'X - 1', 'SUBU': 'X - uCF'}
WRT_ORDER = list(uasm.WRT.items())
# 74181, logica ativa em alto (M=1) e aritmetica (M=0, sem carry)
LOGIC = ['~A', '~(A | B)', '~A & B', '0', '~(A & B)', '~B', 'A ^ B', 'A & ~B',
         '~A | B', '~(A ^ B)', 'B', 'A & B', '0xFF', 'A | ~B', 'A | B', 'A']
ARITH = ['A', 'A | B', 'A | ~B', '-1', 'A + (A & ~B)', '(A | B) + (A & ~B)', 'A - B - 1', '(A & ~B) - 1',
         'A + (A & B)', 'A + B', '(A | ~B) + (A & B)', '(A & B) - 1', 'A + A', '(A | B) + A', '(A | ~B) + A', 'A - 1']

def bit(r, rom, b): return (r[rom] >> b) & 1

def decode(r, addr):
    """15 bytes -> lista de linhas legiveis"""
    L = []
    # ---- escritas
    wr = [n for n, (rom, b) in WRT_ORDER if not bit(r, rom, b)]
    mar_pc = bit(r, 11, 3); mdr_data = bit(r, 8, 4)
    mem_dst = [n for n in wr if mdr_data and n in ('MDRL', 'MDRH')]
    pc_dst = [n for n in wr if mar_pc and n in ('MARL', 'MARH')]
    ir = 'IR' in wr
    z_dst = [n for n in wr if n not in mem_dst and n not in pc_dst and n != 'IR']
    # ---- ALU
    asrc = (r[3] >> 5) | ((r[4] & 7) << 3)
    s = (r[4] >> 3) & 15; m = r[4] >> 7
    cfsrc = r[5] & 3; cfinv = (r[5] >> 2) & 1; coinv = (r[5] >> 5) & 1
    key = (s, m, 0, 0, 0) if m else (s, m, cfsrc, cfinv, coinv)
    op = OPN.get(key)
    x = XNAME.get(asrc, 'W%d' % asrc).lower(); y = YNAME.get(r[7] & 7, 'Y%d' % (r[7] & 7))
    ys = '0x%02X' % r[13] if y == 'IMM' else y.lower()
    sh = (r[3] >> 3) & 3; shin = SHN.get(r[3] & 7, '?')
    if op:
        e = EXPR[op].replace('X', x, 1) if 'X' in EXPR[op] else EXPR[op]
        e = e.replace('Y', ys) if 'Y' in EXPR[op] else e
    elif m:
        e = LOGIC[s].replace('A', x).replace('B', ys)
    else:
        e = ARITH[s].replace('A', x).replace('B', ys)
        srcv = {0: '1', 1: 'CF', 2: 'uCF', 3: '0'}[cfsrc]     # pino CN (ativo baixo)
        cn = srcv if not cfinv else {'1': '0', '0': '1', 'CF': '~CF', 'uCF': '~uCF'}[srcv]
        cin = {'1': '', '0': ' + 1', 'CF': ' + ~CF', 'uCF': ' + ~uCF', '~CF': ' + CF', '~uCF': ' + uCF'}[cn]
        e = e + cin + (' (cf inv)' if coinv else '')
    if sh == 1: e = '(%s) >> 1, in=%s' % (e, shin)
    elif sh == 2: e = '(%s) << 1, in=%s' % (e, shin)
    elif sh == 3: e = 'sext(%s)' % e
    zf = ZFN[(r[5] >> 3) & 3]; cf = CFN.get(((r[5] >> 6) & 3) | ((r[6] & 1) << 2), '?')
    sf = SFN[(r[6] >> 1) & 3]; of = OFN.get((r[6] >> 3) & 7, '?')
    uz = UZN[r[2] & 3]; uc = UCN[(r[2] >> 2) & 3]; us = (r[2] >> 4) & 1; uo = (r[2] >> 5) & 1
    flags = [(n, v) for n, v in (('ZF', zf), ('CF', cf), ('SF', sf), ('OF', of)) if v != 'keep']
    uflags = [(n, v) for n, v in (('uZF', uz), ('uCF', uc)) if v != 'keep']
    if us: uflags.append(('uSF', 'z7'))
    if uo: uflags.append(('uOF', 'alu'))
    if z_dst:
        L.append('%s <-- %s' % (', '.join(z_dst).lower(), e))
    elif flags or uflags:
        L.append('alu = %s' % e)
    if flags: L.append('flags: ' + ' '.join('%s=%s' % f for f in flags))
    if uflags: L.append('uflags: ' + ' '.join('%s=%s' % f for f in uflags))
    # ---- barramento
    rd = bit(r, 6, 6); wrb = bit(r, 6, 7)
    if rd: L.append('read [mar]')
    if mem_dst: L.append('%s <-- data' % ', '.join(mem_dst).lower())
    if ir: L.append('ir <-- data')
    if wrb: L.append('write [mar] <-- %s' % ('mdrh' if bit(r, 8, 5) else 'mdrl'))
    if pc_dst: L.append('%s <-- pc' % ', '.join(pc_dst).lower())
    if bit(r, 12, 1): L.append('force user ptb')
    if bit(r, 11, 7): L.append('page table write')
    if bit(r, 11, 4): L.append('int ack')
    if bit(r, 11, 5): L.append('clear all ints')
    if bit(r, 14, 0): L.append('nmi ack')
    # ---- proximo
    typ = r[0] & 3; o7 = (r[0] >> 2) | ((r[1] & 1) << 6)
    off = o7 - 128 if o7 & 64 else o7
    inv = (r[1] >> 1) & 1; usrc = (r[1] >> 2) & 1; cond = (r[1] >> 3) & 15
    esc0 = r[1] >> 7; esc1 = r[10] >> 7
    if typ == 0:
        L.append('' if off == 1 else 'goto %04X' % (addr + off))
    elif typ == 1:
        c = CNAME.get(cond, 'cond%d' % cond)
        if usrc and c in ('ZF', 'CF', 'SF', 'OF'): c = 'u' + c
        L.append('if (%s%s) goto %04X else +1' % ('!' if inv else '', c, addr + off))
    elif typ == 2:
        L.append('fetch')
    else:
        L.append('next by IR' + ('' if (esc0, esc1) == (1, 0) else ' (esc0=%d esc1=%d)' % (esc0, esc1)))
    return [l for l in L if l]

def build_desc(img, names, tag):
    out = bytearray(16384 * 256 + 256 * 256)
    for a, wd in img.words.items():
        owner = img.owner.get(a, '?'); k = img.step.get(a, 0)
        head = '[%s%s #%d]' % (owner, (' ' + tag(owner)) if tag(owner) else '', k)
        lines = [head]
        if img.desc.get(a): lines.append('; ' + img.desc[a])
        lines += decode(wd, a)
        t = '\r\n'.join(lines).encode('ascii', 'replace')
        while len(t) > 255 and len(lines) > 2:
            # tira primeiro o comentario, depois corta
            if lines[1].startswith(';'): lines.pop(1)
            else: break
            t = '\r\n'.join(lines).encode('ascii', 'replace')
        t = t[:255]
        out[a * 256:a * 256 + len(t)] = t
    for op in range(256):
        t = names[op].encode('ascii', 'replace')[:255]
        b = 0x400000 + op * 256
        out[b:b + len(t)] = t
    return out

# ------------------------------------------------------------------ mnemonicos Z80
R8 = ['B', 'C', 'D', 'E', 'H', 'L', '(HL)', 'A']
RP = ['BC', 'DE', 'HL', 'SP']; RP2 = ['BC', 'DE', 'HL', 'AF']
CC = ['NZ', 'Z', 'NC', 'C', 'PO', 'PE', 'P', 'M']
ALU = ['ADD A,', 'ADC A,', 'SUB ', 'SBC A,', 'AND ', 'XOR ', 'OR ', 'CP ']
ROT = ['RLC', 'RRC', 'RL', 'RR', 'SLA', 'SRA', 'SLL', 'SRL']

def z80_main(op, hl='HL'):
    x, y, z, p, q = op >> 6, (op >> 3) & 7, op & 7, (op >> 4) & 3, (op >> 3) & 1
    r8 = list(R8)
    if hl != 'HL':
        r8[4], r8[5], r8[6] = hl + 'H', hl + 'L', '(%s+d)' % hl
    rp = [hl if v == 'HL' else v for v in RP]; rp2 = [hl if v == 'HL' else v for v in RP2]
    if x == 1:
        if op == 0x76: return 'HALT'
        a, b = r8[y], r8[z]
        if hl != 'HL' and 6 in (y, z):         # LD H,(IX+d) usa H/L normais
            a = R8[y] if z == 6 else a; b = R8[z] if y == 6 else b
        return 'LD %s,%s' % (a, b)
    if x == 2: return ALU[y] + r8[z]
    if x == 0:
        if z == 0: return ['NOP', "EX AF,AF'", 'DJNZ e', 'JR e', 'JR NZ,e', 'JR Z,e', 'JR NC,e', 'JR C,e'][y]
        if z == 1: return ('LD %s,nn' % rp[p]) if q == 0 else ('ADD %s,%s' % (hl, rp[p]))
        if z == 2: return ['LD (BC),A', 'LD A,(BC)', 'LD (DE),A', 'LD A,(DE)', 'LD (nn),%s' % hl,
                           'LD %s,(nn)' % hl, 'LD (nn),A', 'LD A,(nn)'][y]
        if z == 3: return ('INC ' if q == 0 else 'DEC ') + rp[p]
        if z == 4: return 'INC ' + r8[y]
        if z == 5: return 'DEC ' + r8[y]
        if z == 6: return 'LD %s,n' % r8[y]
        return ['RLCA', 'RRCA', 'RLA', 'RRA', 'DAA', 'CPL', 'SCF', 'CCF'][y]
    if z == 0: return 'RET ' + CC[y]
    if z == 1:
        if q == 0: return 'POP ' + rp2[p]
        return ['RET', 'EXX', 'JP (%s)' % hl, 'LD SP,%s' % hl][p]
    if z == 2: return 'JP %s,nn' % CC[y]
    if z == 3: return ['JP nn', '(prefixo CB)', 'OUT (n),A', 'IN A,(n)', 'EX (SP),%s' % hl,
                       'EX DE,HL', 'DI', 'EI'][y]
    if z == 4: return 'CALL %s,nn' % CC[y]
    if z == 5:
        if q == 0: return 'PUSH ' + rp2[p]
        return ['CALL nn', '(prefixo DD)', '(prefixo ED)', '(prefixo FD)'][p]
    if z == 6: return ALU[y] + 'n'
    return 'RST %02XH' % (y * 8)

def z80_cb(op):
    x, y, z = op >> 6, (op >> 3) & 7, op & 7
    if x == 0: return '%s %s' % (ROT[y], R8[z])
    return '%s %d,%s' % (['', 'BIT', 'RES', 'SET'][x], y, R8[z])

def z80_ed(op):
    x, y, z, p, q = op >> 6, (op >> 3) & 7, op & 7, (op >> 4) & 3, (op >> 3) & 1
    if x == 1:
        if z == 0: return 'IN %s,(C)' % (R8[y] if y != 6 else 'F')
        if z == 1: return 'OUT (C),%s' % (R8[y] if y != 6 else '0')
        if z == 2: return ('SBC HL,' if q == 0 else 'ADC HL,') + RP[p]
        if z == 3: return ('LD (nn),%s' if q == 0 else 'LD %s,(nn)') % RP[p]
        if z == 4: return 'NEG'
        if z == 5: return 'RETI' if y == 1 else 'RETN'
        if z == 6: return 'IM %s' % ['0', '0/1', '1', '2', '0', '0/1', '1', '2'][y]
        return ['LD I,A', 'LD R,A', 'LD A,I', 'LD A,R', 'RRD', 'RLD', 'NOP*', 'NOP*'][y]
    if x == 2 and z <= 3 and y >= 4:
        return [['LDI', 'CPI', 'INI', 'OUTI'], ['LDD', 'CPD', 'IND', 'OUTD'],
                ['LDIR', 'CPIR', 'INIR', 'OTIR'], ['LDDR', 'CPDR', 'INDR', 'OTDR']][y - 4][z]
    return 'NOP*'

def z80_names(img):
    n = []
    for op in range(256):
        parts = ['%s' % z80_main(op)]
        if ('ed%02X' % op) in img.owner.values(): parts.append('ED: ' + z80_ed(op))
        parts.append('CB: ' + z80_cb(op))
        parts.append('DD/FD: ' + (z80_main(op, 'IX') if op != 0xCB else '(prefixo DDCB/FDCB d op)'))
        if op == 0: parts[0] = 'NOP (rst/fetch/trap/dma)'
        n.append('; '.join(parts))
    return n

def z80_tag(owner):
    try:
        if owner.startswith('main'): return z80_main(int(owner[4:], 16))
        if owner.startswith('ed'): return 'ED ' + z80_ed(int(owner[2:], 16))
        if owner.startswith('cb'): return 'CB ' + z80_cb(int(owner[2:], 16))
        if owner.startswith('ix'): return 'DDCB/FDCB d op' if owner == 'ixCB' else 'DD/FD ' + z80_main(int(owner[2:], 16), 'IX')
    except ValueError:
        pass
    return ''

if __name__ == '__main__':
    cpu, out = sys.argv[1], sys.argv[2]
    if cpu == '8080':
        import gen8080 as g
        img, sizes, blank = g.build()
        m = g.mnemonics()
        names = ['NOP (rst/fetch/trap/dma)' if op == 0 else m[op] for op in range(256)]
        tag = lambda o: m[int(o[2:], 16)] if o.startswith('op') else ''
    else:
        import genz80 as g
        img, blank = g.build()
        names = z80_names(img); tag = z80_tag
    data = build_desc(img, names, tag)
    open(os.path.join(out, 'rom'), 'wb').write(data)
    print('rom: %d bytes, %d passos descritos' % (len(data), len(img.words)))
