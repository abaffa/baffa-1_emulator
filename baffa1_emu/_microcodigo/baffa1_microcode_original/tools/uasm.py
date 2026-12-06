# Baffa-1 micro-assembler
# Builds 120-bit microwords (15 ROMs x 16K) from named fields.
# Field map and polarities follow baffa1emu (src/microword.cpp), i.e. the schematic.
import itertools

# ---------------------------------------------------------------- 74181 model
def alu181(a, b, s, m, cn_pin):
    s0 = 0xFF if s & 1 else 0; s1 = 0xFF if s & 2 else 0
    s2 = 0xFF if s & 4 else 0; s3 = 0xFF if s & 8 else 0
    p = (a | (b & s0) | (~b & s1)) & 0xFF
    q = ((a & ~b & s2) | (a & b & s3)) & 0xFF
    tot = p + q + (0 if cn_pin else 1)
    cn4 = 0 if tot & 0x100 else 1
    if m:
        return (~(p ^ q)) & 0xFF, cn4
    return tot & 0xFF, cn4

# symbolic ALU operations:
#   name: (S, M, cf_in_src, cf_in_inv, cf_out_inv)
#   cf_in_src: 0=VCC 1=MSWH.CF 2=U.CF 3=GND ; CN pin = src ^ inv (active low carry in)
#   final CF = CN+4 ^ out_inv
OPS = {
    'PASSX': (15, 1, 0, 0, 0),
    'PASSY': (10, 1, 0, 0, 0),
    'AND':   (11, 1, 0, 0, 0),
    'OR':    (14, 1, 0, 0, 0),
    'XOR':   (6, 1, 0, 0, 0),
    'XNOR':  (9, 1, 0, 0, 0),
    'NOTX':  (0, 1, 0, 0, 0),
    'ANDNX': (2, 1, 0, 0, 0),   # ~X & Y
    'ZERO':  (3, 1, 0, 0, 0),
    'ADD':   (9, 0, 0, 0, 1),   # X+Y            CF = carry
    'ADC':   (9, 0, 1, 1, 1),   # X+Y+CF         CF = carry
    'ADCU':  (9, 0, 2, 1, 1),   # X+Y+uCF        CF = carry
    'SUB':   (6, 0, 3, 0, 0),   # X-Y            CF = borrow
    'SBB':   (6, 0, 1, 0, 0),   # X-Y-CF         CF = borrow
    'SBBU':  (6, 0, 2, 0, 0),   # X-Y-uCF        CF = borrow
    'INC':   (0, 0, 3, 0, 1),   # X+1            CF = carry
    'ADDU':  (0, 0, 2, 1, 1),   # X+uCF          CF = carry
    'DEC':   (15, 0, 0, 0, 0),  # X-1            CF = borrow
    'SUBU':  (15, 0, 2, 0, 0),  # X-uCF          CF = borrow
}

def _check_ops():
    rng = range(256)
    def ev(op, a, b, cf):
        s, m, src, inv, oinv = OPS[op]
        srcv = {0: 1, 1: cf, 2: cf, 3: 0}[src]
        f, c4 = alu181(a, b, s, m, srcv ^ inv)
        return f, c4 ^ oinv
    for a in rng:
        for b in (0, 1, 0x55, 0x80, 0xFF, a ^ 0x3C):
            for cf in (0, 1):
                assert ev('PASSX', a, b, cf)[0] == a
                assert ev('PASSY', a, b, cf)[0] == b
                assert ev('AND', a, b, cf)[0] == a & b
                assert ev('OR', a, b, cf)[0] == a | b
                assert ev('XOR', a, b, cf)[0] == a ^ b
                assert ev('XNOR', a, b, cf)[0] == (~(a ^ b)) & 255
                assert ev('NOTX', a, b, cf)[0] == (~a) & 255
                assert ev('ANDNX', a, b, cf)[0] == (~a) & b & 255
                assert ev('ZERO', a, b, cf)[0] == 0
                t = a + b; assert ev('ADD', a, b, cf) == (t & 255, t >> 8)
                t = a + b + cf; assert ev('ADC', a, b, cf) == (t & 255, t >> 8)
                assert ev('ADCU', a, b, cf) == (t & 255, t >> 8)
                t = a - b; assert ev('SUB', a, b, cf) == (t & 255, 1 if t < 0 else 0)
                t = a - b - cf; assert ev('SBB', a, b, cf) == (t & 255, 1 if t < 0 else 0)
                assert ev('SBBU', a, b, cf) == (t & 255, 1 if t < 0 else 0)
                t = a + 1; assert ev('INC', a, b, cf) == (t & 255, t >> 8)
                t = a + cf; assert ev('ADDU', a, b, cf) == (t & 255, t >> 8)
                t = a - 1; assert ev('DEC', a, b, cf) == (t & 255, 1 if t < 0 else 0)
                t = a - cf; assert ev('SUBU', a, b, cf) == (t & 255, 1 if t < 0 else 0)
_check_ops()

# W-bus sources (ALU_A_SRC 0..31) and the MSW/G mux (ALU_A_SRC bit5)
XSRC = {n: i for i, n in enumerate(['AL', 'AH', 'BL', 'BH', 'CL', 'CH', 'DL', 'DH',
                                    'SPL', 'SPH', 'BPL', 'BPH', 'SIL', 'SIH', 'DIL', 'DIH',
                                    'PCL', 'PCH', 'MARL', 'MARH', 'MDRL', 'MDRH', 'TDRL', 'TDRH',
                                    'SSPL', 'SSPH', 'INTCODE', 'MASKS', 'INTSTATUS'])}
XSRC.update({'MSWH': 32, 'MSWL': 33, 'GL': 34, 'GH': 35})
YSRC = {'IMM': 0, 'MDRL': 4, 'MDRH': 5, 'TDRL': 6, 'TDRH': 7}

# register write strobes (active low): name -> (rom, bit)
WRT = {'DL': (7, 4), 'DH': (7, 5), 'CL': (7, 6), 'CH': (7, 7),
       'BL': (8, 0), 'BH': (8, 1), 'AL': (8, 2), 'AH': (8, 3), 'MDRL': (8, 7),
       'MDRH': (9, 0), 'TDRL': (9, 1), 'TDRH': (9, 2), 'DIL': (9, 3), 'DIH': (9, 4),
       'SIL': (9, 5), 'SIH': (9, 6), 'MARL': (9, 7),
       'MARH': (10, 0), 'BPL': (10, 1), 'BPH': (10, 2), 'PCL': (10, 3), 'PCH': (10, 4),
       'SPL': (10, 5), 'SPH': (10, 6),
       'INTVEC': (11, 1), 'MASKS': (11, 2), 'PTB': (11, 6),
       'GL': (12, 6), 'GH': (12, 7), 'IR': (2, 6), 'MSWL': (2, 7)}

COND = {'ZF': 0, 'CF': 1, 'SF': 2, 'OF': 3, 'LT': 4, 'LE': 5, 'BE': 6, 'DMA': 7,
        'MODE': 8, 'WAIT': 9, 'INTPEND': 10, 'EXT': 11, 'DIR': 12, 'DISPREG': 13}
ZF_SRC = {'keep': 0, 'alu': 1, 'and': 2, 'z0': 3}
CF_SRC = {'keep': 0, 'alu': 1, 'a0': 2, 'z1': 3, 'a7': 4, 'zero': 5}
SF_SRC = {'keep': 0, 'z7': 1, 'zero': 2, 'z2': 3}
OF_SRC = {'keep': 0, 'alu': 1, 'z7': 2, 'z3': 3, 'x': 4, 'zero': 5}
UZF = {'keep': 0, 'alu': 1, 'and': 2, 'zero': 3}
UCF = {'keep': 0, 'alu': 1, 'a0': 2, 'a7': 3}
SHIN = {'0': 0, 'ucf': 1, 'cf': 2, 'a0': 3, 'a7': 4, '1': 5}
SHIFT = {None: 0, 'R': 1, 'L': 2, 'SEXT': 3}

def W(**kw):
    return dict(kw)

def encode(word, addr, labels):
    """word: dict of symbolic fields -> 15 bytes"""
    k = dict(word)
    r = [0] * 15
    def setb(rom, bit, v=1):
        if v: r[rom] |= (1 << bit)
        else: r[rom] &= ~(1 << bit)
    # inactive defaults: all *_WRT high, esc_in_src high (as in the original ROMs)
    for n, (rom, bit) in WRT.items(): setb(rom, bit, 1)
    setb(11, 0, 1)
    # ---- next address
    nxt = k.pop('next', '+1')
    typ, off, cond, inv, usrc, esc0 = 0, 1, 0, 0, 0, 0
    esc1 = 0
    if isinstance(nxt, tuple) and nxt[0] == 'ir':
        typ = 3; esc0, esc1 = nxt[1], nxt[2]; nxt = '__ir'
    if nxt == '__ir':
        pass
    elif nxt == '+1':
        pass
    elif nxt == 'fetch':
        typ = 2
    elif nxt == 'ir':
        typ = 3; esc0 = 1
    elif nxt[0] == 'j':
        off = labels[nxt[1]] - addr
    elif nxt[0] == 'b':
        typ = 1
        cname = nxt[1]; tgt = nxt[2]
        inv = 1 if (len(nxt) > 3 and nxt[3]) else 0
        usrc = 1 if (len(nxt) > 4 and nxt[4]) else 0
        cond = COND[cname]
        off = (labels[tgt] if isinstance(tgt, str) else addr + tgt) - addr
    else:
        raise ValueError(nxt)
    assert -64 <= off <= 63, ('offset out of range', addr, nxt, off)
    o7 = off & 0x7F
    r[0] = typ | ((o7 & 0x3F) << 2)
    r[1] = (o7 >> 6) | (inv << 1) | (usrc << 2) | (cond << 3) | (esc0 << 7)
    # ---- ALU
    op = k.pop('op', None)
    x = k.pop('x', 'AL'); y = k.pop('y', 'IMM'); imm = k.pop('imm', 0)
    sh = k.pop('sh', None); shin = k.pop('shin', '0')
    if op is None:
        op = 'PASSX'
    s, m, cfsrc, cfinv, coinv = OPS[op]
    asrc = XSRC[x]
    r[3] |= SHIFT[sh] << 3 | SHIN[shin] | (asrc & 7) << 5
    r[4] |= (asrc >> 3) & 7 | s << 3 | m << 7
    r[5] |= cfsrc | cfinv << 2 | coinv << 5
    r[7] |= YSRC[y]
    r[13] = imm & 0xFF
    # ---- flags
    zf = ZF_SRC[k.pop('zf', 'keep')]; cf = CF_SRC[k.pop('cf', 'keep')]
    sf = SF_SRC[k.pop('sf', 'keep')]; of = OF_SRC[k.pop('of', 'keep')]
    r[5] |= zf << 3 | (cf & 3) << 6
    r[6] |= cf >> 2 | sf << 1 | of << 3
    uz = UZF[k.pop('uzf', 'keep')]; uc = UCF[k.pop('ucf', 'keep')]
    us = 1 if k.pop('usf', 'keep') == 'z7' else 0
    uo = 1 if k.pop('uof', 'keep') == 'alu' else 0
    r[2] |= uz | uc << 2 | us << 4 | uo << 5
    # ---- register writes
    w = list(k.pop('w', []))
    mar_pc = k.pop('mar_pc', False)
    mdr_data = list(k.pop('mdr_data', []))
    if mar_pc:
        assert 'MARL' not in w and 'MARH' not in w
        setb(11, 3, 1); w += ['MARL', 'MARH']
    if mdr_data:
        assert 'MDRL' not in w and 'MDRH' not in w
        setb(8, 4, 1); w += mdr_data
    if k.pop('ir', False): w.append('IR')
    for n in w:
        rom, bit = WRT[n]; setb(rom, bit, 0)
    # ---- bus
    if k.pop('rd', False): setb(6, 6, 1)
    wr = k.pop('wr', None)
    if wr:
        setb(6, 7, 1); setb(8, 6, 1); setb(8, 5, 1 if wr == 'H' else 0)
    if k.pop('force', False): setb(12, 1, 1)
    if k.pop('pt_we', False): setb(11, 7, 1); setb(12, 0, 1)
    if k.pop('int_ack', False): setb(11, 4, 1)
    if k.pop('clr_ints', False): setb(11, 5, 1)
    k.pop('comment', None)
    assert not k, ('unknown fields', k)
    setb(10, 7, esc1)
    return bytes(r)

class Image:
    def __init__(self):
        self.words = {}
        self.owner = {}
        self.desc = {}
        self.step = {}
    def place(self, name, items, regions):
        """items: list of words (dict) and ('label', name) tuples.
        regions: list of (start, end_inclusive) address ranges; a jump is inserted
        at the end of each region when the routine continues in the next one."""
        # layout pass
        addrs = []; labels = {}
        ri = 0; a = regions[0][0]
        seq = []
        for it in items:
            if isinstance(it, tuple) and it[0] == 'label':
                seq.append(it); continue
            seq.append(it)
        out = []  # (addr, word)
        pending_labels = []
        i = 0
        while i < len(seq):
            it = seq[i]
            if isinstance(it, tuple):
                pending_labels.append(it[1]); i += 1; continue
            start, end = regions[ri]
            more_words = any(not isinstance(t, tuple) for t in seq[i + 1:])
            if a == end and more_words:
                # last word of region: jump to next region
                ri += 1
                assert ri < len(regions), (name, 'out of space')
                nxt_start = regions[ri][0]
                out.append((a, {'next': ('j', '__r%d' % ri)}))
                labels['__r%d' % ri] = nxt_start
                a = nxt_start
                continue
            for lb in pending_labels: labels[lb] = a
            pending_labels = []
            out.append((a, it))
            a += 1
            if a > end and i + 1 < len(seq):
                ri += 1
                if ri < len(regions): a = regions[ri][0]
            i += 1
        for lb in pending_labels: labels[lb] = a
        for k_, (addr, wd) in enumerate(out):
            assert 0 <= addr < 16384
            self.step[addr] = k_
            assert addr not in self.words, (name, hex(addr), 'already used by', self.owner.get(addr))
            self.words[addr] = encode(wd, addr, labels)
            self.owner[addr] = name
            if wd.get('comment'): self.desc[addr] = wd['comment']
        return labels, len(out)
    def roms(self, blank):
        R = [bytearray(blank[i] for _ in range(16384)) for i in range(15)]
        for a, wd in self.words.items():
            for i in range(15): R[i][a] = wd[i]
        return R
