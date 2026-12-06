# Baffa-1: microcode implementing the Zilog Z80 instruction set
#
# Requires the U_ESCAPE_1 wire (baffa1emu: make ESCAPE1=1). Dispatch tables:
#   IR*64 + 16  main table   (U_ESCAPE_0=1, U_ESCAPE_1=0)   NOP(00) lands on the fetch word
#   IR*64 + 32  ED table     (U_ESCAPE_0=0, U_ESCAPE_1=1)   ED 00 lands on the trap (handled)
#   IR*64 + 48  CB table     (U_ESCAPE_0=1, U_ESCAPE_1=1)
#   IR*64 + 0   DD/FD table  (U_ESCAPE_0=0, U_ESCAPE_1=0)   (DD/FD 00 is filtered by the prefix)
# Each entry owns 16 words; longer routines continue in free space found by the allocator.
#
# Registers   A=AL F=flags B=BH C=BL D=CH E=CL H=DH L=DL SP PC  IX=SI IY=DI
#             A'=AH F'=GL (packed)  BC' DE' HL' I R IM in a hidden RAM page
#             BP = copy of IX/IY during a DD/FD instruction, MSW_L.DIR = 1 for IX
# Flags       Z C S P/V in MSW_H (ZF CF SF OF); H (bit4) and N (bit1) in GH
#             parity comes from two 256-byte tables in the hidden page
#             (entry = P<<3, and | 10h in the second table for AND/BIT, H=1)
# Memory      Z2 MMU (ports 78h-7Bh) emulated on page table 0: bank b -> frames b*8..b*8+7
#             table 1 (FORCE_USER_PTB, PTB=1): page 0 = hidden frame 7FFh, page 31 = I/O
# I/O ports   80h-87h UART0 (FF80h)  10h-17h IDE (FFD0h)  78h-7Bh MMU  others: none (reads FFh)
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from uasm import W, Image, encode

R = {0: 'BH', 1: 'BL', 2: 'CH', 3: 'CL', 4: 'DH', 5: 'DL', 7: 'AL'}
RI = dict(R); RI[4] = 'BPH'; RI[5] = 'BPL'
RP = {0: ('BL', 'BH'), 1: ('CL', 'CH'), 2: ('DL', 'DH'), 3: ('SPL', 'SPH')}
L = lambda n: ('label', n)
MAIN, ED, CB, IDX = (1, 0), (0, 1), (1, 1), (0, 0)       # (esc0, esc1)
BASE = {MAIN: 16, ED: 32, CB: 48, IDX: 0}
HID_TAB_OR, HID_TAB_AND, HID_REGS = 0x00, 0x01, 0x02     # MARH values inside the hidden page

def FETCH(**kw): return W(next='fetch', **kw)

_uid = [0]
def uid(p='l'):
    _uid[0] += 1
    return '%s%d_' % (p, _uid[0])

def nofetch(words):
    """turn the final FETCH of a list into a plain +1 word"""
    w = list(words)
    for i in range(len(w) - 1, -1, -1):
        if isinstance(w[i], dict):
            d = dict(w[i]); assert d.get('next') == 'fetch', d; d.pop('next'); w[i] = d; return w
    raise ValueError

# ---------------------------------------------------------------- basic blocks
def imm8(dst='MDRL'):
    return [W(rd=True, mdr_data=[dst], x='MARL', op='INC', w=['MARL', 'PCL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH', 'PCH'])]

def imm16():
    return imm8('MDRL') + imm8('MDRH')

def mar_from(lo, hi):
    return [W(x=lo, op='PASSX', w=['MARL']), W(x=hi, op='PASSX', w=['MARH'])]

def mar_inc():
    return [W(x='MARL', op='INC', w=['MARL'], ucf='alu'), W(x='MARH', op='ADDU', w=['MARH'])]

def mar_dec():
    return [W(x='MARL', op='DEC', w=['MARL'], ucf='alu'), W(x='MARH', op='SUBU', w=['MARH'])]

def inc16(lo, hi):
    return [W(x=lo, op='INC', w=[lo], ucf='alu'), W(x=hi, op='ADDU', w=[hi])]

def dec16(lo, hi):
    return [W(x=lo, op='DEC', w=[lo], ucf='alu'), W(x=hi, op='SUBU', w=[hi])]

def push16(hi, lo):
    return [W(x='SPL', op='DEC', w=['SPL', 'MARL'], ucf='alu'),
            W(x='SPH', op='SUBU', w=['SPH', 'MARH']),
            W(x=hi, op='PASSX', w=['MDRL']), W(wr='L'),
            W(x='MARL', op='DEC', w=['MARL', 'SPL'], ucf='alu'),
            W(x='MARH', op='SUBU', w=['MARH', 'SPH']),
            W(x=lo, op='PASSX', w=['MDRL']), W(wr='L')]

def pop16():
    return [W(x='SPL', op='PASSX', w=['MARL']), W(x='SPH', op='PASSX', w=['MARH']),
            W(rd=True, mdr_data=['MDRL'], x='MARL', op='INC', w=['MARL', 'SPL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH', 'SPH']),
            W(rd=True, mdr_data=['MDRH'], x='MARL', op='INC', w=['MARL', 'SPL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH', 'SPH'])]

def jump_to_mdr():
    return [W(x='MDRL', op='PASSX', w=['PCL', 'MARL']),
            FETCH(x='MDRH', op='PASSX', w=['PCH', 'MARH'])]

def skipn(n):
    return [W(x='MARL', y='IMM', imm=n, op='ADD', w=['MARL', 'PCL'], ucf='alu'),
            FETCH(x='MARH', op='ADDU', w=['MARH', 'PCH'])]

def pc_minus2():
    return [W(x='PCL', y='IMM', imm=2, op='SUB', w=['PCL', 'MARL'], ucf='alu'),
            FETCH(x='PCH', op='SUBU', w=['PCH', 'MARH'])]

def hn(h, n):
    return W(y='IMM', imm=(h << 4) | (n << 1), op='PASSY', w=['GH'])

def plook(table, last_extra=None):
    """MARL already holds the value: P/V <- parity, GH <- table entry (H, N=0); fetch"""
    fin = dict(x='MDRH', op='PASSX', of='z3', w=['GH'], mar_pc=True)
    if last_extra: fin.update(last_extra)
    return [W(y='IMM', imm=table, op='PASSY', w=['MARH']),
            W(rd=True, force=True, mdr_data=['MDRH']),
            FETCH(**fin)]

def plook_nogh(table):
    return [W(y='IMM', imm=table, op='PASSY', w=['MARH']),
            W(rd=True, force=True, mdr_data=['MDRH']),
            FETCH(x='MDRH', op='PASSX', of='z3', mar_pc=True)]

CC = [('ZF', True), ('ZF', False), ('CF', True), ('CF', False),
      ('OF', True), ('OF', False), ('SF', True), ('SF', False)]   # NZ Z NC C PO PE P M (inv = branch when flag 0)

def cond_br(ccc, tgt):
    f, inv = CC[ccc]
    return W(next=('b', f, tgt, inv))

# ---------------------------------------------------------------- flags pack / unpack
def pack_f(dst='TDRL'):
    t = uid('pk')
    out = [W(x='GH', y='IMM', imm=0x12, op='AND', w=[dst])]
    for i, (f, bit) in enumerate((('SF', 0x80), ('ZF', 0x40), ('OF', 0x04), ('CF', 0x01))):
        out += [W(next=('b', f, t + str(i), True)), W(x=dst, y='IMM', imm=bit, op='OR', w=[dst]), L(t + str(i))]
    return out

def unpack_f(src):
    return [W(x=src, op='PASSX', cf='a0', sf='z7'),
            W(x=src, op='PASSX', sh='L', shin='0', of='z3'),
            W(x=src, y='IMM', imm=0x40, op='ANDNX', zf='alu'),
            W(x=src, y='IMM', imm=0x12, op='AND', w=['GH'])]

# ---------------------------------------------------------------- 8-bit ALU
def alu(op, pre, fin_extra=None):
    """op 0..7 = ADD ADC SUB SBC AND XOR OR CP ; operand in MDRL after `pre`"""
    name = ['ADD', 'ADC', 'SUB', 'SBC', 'AND', 'XOR', 'OR', 'CP'][op]
    if name in ('AND', 'XOR', 'OR'):
        o = {'AND': 'AND', 'XOR': 'XOR', 'OR': 'OR'}[name]
        return pre + [W(x='AL', y='MDRL', op=o, w=['AL', 'MARL'], zf='alu', sf='z7', cf='zero')] + \
               plook(HID_TAB_AND if name == 'AND' else HID_TAB_OR)
    aop = {'ADD': 'ADD', 'ADC': 'ADC', 'SUB': 'SUB', 'SBC': 'SBB', 'CP': 'SUB'}[name]
    dst = ['TDRL'] + ([] if name == 'CP' else ['AL'])
    sub = name in ('SUB', 'SBC', 'CP')
    out = pre + [W(x='AL', y='MDRL', op='XOR', w=['TDRH']),
                 W(x='AL', y='MDRL', op=aop, w=dst, zf='alu', sf='z7', cf='alu', of='alu'),
                 W(x='TDRH', y='TDRL', op='XOR', w=['TDRH'])]
    if sub:
        out += [W(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH']),
                FETCH(x='GH', y='IMM', imm=0x02, op='OR', w=['GH'])]
    else:
        out += [FETCH(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH'])]
    return out

def operand(src, regs=R):
    if src == 'imm':
        return imm8()
    if src == 6:
        return mar_from('DL', 'DH') + [W(rd=True, mdr_data=['MDRL'], mar_pc=True)]
    return [W(x=regs[src], op='PASSX', w=['MDRL'])]

def incdec8(r, dec):
    """INC/DEC register r (C unaffected)"""
    out = [W(x=r, op='PASSX', w=['TDRH']),
           W(x=r, y='IMM', imm=1, op='SUB' if dec else 'ADD', w=[r, 'TDRL'], zf='alu', sf='z7', of='alu'),
           W(x='TDRH', y='TDRL', op='XOR', w=['TDRH'])]
    if dec:
        return out + [W(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH']),
                      FETCH(x='GH', y='IMM', imm=0x02, op='OR', w=['GH'])]
    return out + [FETCH(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH'])]

def incdec_mem(dec, addr_words):
    """INC/DEC (addr) - addr_words leave MAR = address"""
    out = addr_words + [
        W(rd=True, mdr_data=['MDRL']),
        W(x='MDRL', op='PASSX', w=['TDRH']),
        W(x='MDRL', y='IMM', imm=1, op='SUB' if dec else 'ADD', w=['MDRL', 'TDRL'], zf='alu', sf='z7', of='alu'),
        W(wr='L'),
        W(x='TDRH', y='TDRL', op='XOR', w=['TDRH'])]
    if dec:
        return out + [W(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH']),
                      FETCH(x='GH', y='IMM', imm=0x02, op='OR', w=['GH'], mar_pc=True)]
    return out + [FETCH(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH'], mar_pc=True)]

def add16(dl, dh, sl, sh):
    """ADD dd,ss : H from bit 11, N=0, C ; S Z P/V unaffected"""
    return [W(x=sl, op='PASSX', w=['MDRL']), W(x=sh, op='PASSX', w=['MDRH']),
            W(x=dh, y='MDRH', op='XOR', w=['TDRH']),
            W(x=dl, y='MDRL', op='ADD', w=[dl], ucf='alu'),
            W(x=dh, y='MDRH', op='ADCU', w=[dh, 'TDRL'], cf='alu'),
            W(x='TDRH', y='TDRL', op='XOR', w=['TDRH']),
            FETCH(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH'])]

def adcsbc16(sl, sh, sub):
    return [W(x=sl, op='PASSX', w=['MDRL']), W(x=sh, op='PASSX', w=['MDRH']),
            W(x='DH', y='MDRH', op='XOR', w=['TDRH']),
            W(x='DL', y='MDRL', op='SBB' if sub else 'ADC', w=['DL'], ucf='alu', zf='alu'),
            W(x='DH', y='MDRH', op='SBBU' if sub else 'ADCU', w=['DH', 'TDRL'],
              cf='alu', zf='and', sf='z7', of='alu'),
            W(x='TDRH', y='TDRL', op='XOR', w=['TDRH'])] + (
           [W(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH']),
            FETCH(x='GH', y='IMM', imm=0x02, op='OR', w=['GH'])] if sub else
           [FETCH(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH'])])

# ---------------------------------------------------------------- I/O
def io_decode(port, t):
    """branches to t+'uart', t+'ide', t+'mmu' (only if mmu label exists) or falls through to 'none'"""
    return [W(x=port, y='IMM', imm=0xF8, op='AND', w=['TDRL']),
            W(x='TDRL', y='IMM', imm=0x80, op='XOR', uzf='alu'),
            W(next=('b', 'ZF', t + 'uart', False, True)),
            W(x='TDRL', y='IMM', imm=0x10, op='XOR', uzf='alu'),
            W(next=('b', 'ZF', t + 'ide', False, True))]

def io_in(port, t):
    """value -> MDRL (FFh when no device). MAR is left on the device."""
    return io_decode(port, t) + [
        W(y='IMM', imm=0xFF, op='PASSY', w=['MDRL'], next=('j', t + 'done')),
        L(t + 'uart'), W(x=port, op='PASSX', w=['MARL'], next=('j', t + 'dev')),
        L(t + 'ide'), W(x=port, y='IMM', imm=0xC0, op='OR', w=['MARL']),
        L(t + 'dev'), W(y='IMM', imm=0xFF, op='PASSY', w=['MARH']),
        W(rd=True, force=True, mdr_data=['MDRL']),
        L(t + 'done')]

def io_out(port, data, t):
    """write `data` (register) to port; handles the Z2 MMU registers"""
    return [W(x=port, y='IMM', imm=0xF8, op='AND', w=['TDRL']),
            W(x='TDRL', y='IMM', imm=0x80, op='XOR', uzf='alu'),
            W(next=('b', 'ZF', t + 'uart', False, True)),
            W(x='TDRL', y='IMM', imm=0x10, op='XOR', uzf='alu'),
            W(next=('b', 'ZF', t + 'ide', False, True)),
            W(x='TDRL', y='IMM', imm=0x78, op='XOR', uzf='alu'),
            W(next=('b', 'ZF', t + 'mmu', False, True)),
            W(next=('j', t + 'done')),
            L(t + 'uart'), W(x=port, op='PASSX', w=['MARL'], next=('j', t + 'dev')),
            L(t + 'ide'), W(x=port, y='IMM', imm=0xC0, op='OR', w=['MARL']),
            L(t + 'dev'), W(y='IMM', imm=0xFF, op='PASSY', w=['MARH']),
            W(x=data, op='PASSX', w=['MDRL']),
            W(wr='L', force=True, next=('j', t + 'done')),
            # ---- Z2 MMU: port 78h-7Bh = window 0-3, value = 16K bank number
            L(t + 'mmu'),
            W(x=port, y='IMM', imm=0x04, op='AND', uzf='alu'),
            W(next=('b', 'ZF', t + 'done', True, True)),             # 7Ch-7Fh: ignored
            W(x=port, y='IMM', imm=0x03, op='AND', w=['TDRL']),
            W(x='TDRL', op='PASSX', sh='R', shin='a0', w=['TDRL']),
            W(x='TDRL', op='PASSX', sh='R', shin='a0', w=['MARH']),  # MARH = window << 6
            W(x=data, op='PASSX', sh='L', shin='0', w=['TDRL']),
            W(x='TDRL', op='PASSX', sh='L', shin='0', w=['TDRL']),
            W(x='TDRL', op='PASSX', sh='L', shin='0', w=['TDRL']),   # TDRL = (bank*8) & FFh
            W(x=data, y='IMM', imm=0x20, op='AND', uzf='alu'),
            W(y='IMM', imm=0x30, op='PASSY', w=['TDRH']),
            W(next=('b', 'ZF', t + 'ml', False, True)),
            W(y='IMM', imm=0x31, op='PASSY', w=['TDRH']),
            L(t + 'ml'),
            W(x='TDRL', op='PASSX', w=['MDRL']),
            W(x='TDRH', op='PASSX', w=['MDRH']),
            W(pt_we=True),
            W(x='TDRL', op='INC', w=['TDRL']),
            W(x='MARH', y='IMM', imm=8, op='ADD', w=['MARH']),
            W(x='MARH', y='IMM', imm=0x38, op='AND', uzf='alu'),
            W(next=('b', 'ZF', t + 'ml', True, True)),
            L(t + 'done')]

def bc_nonzero_to_pv(t):
    """P/V <- (BC != 0); leaves uZF = (BC == 0)"""
    return [W(x='BL', op='PASSX', w=['TDRL']),
            W(x='BH', y='TDRL', op='OR', uzf='alu'),
            W(next=('b', 'ZF', t + 'bz', False, True)),
            W(y='IMM', imm=0x08, op='PASSY', of='z3', next=('j', t + 'bd')),
            L(t + 'bz'), W(y='IMM', imm=0x00, op='PASSY', of='z3'),
            L(t + 'bd')]

# ---------------------------------------------------------------- hidden page helpers
def hid_read(off, dst='MDRL'):
    return [W(y='IMM', imm=HID_REGS, op='PASSY', w=['MARH']),
            W(y='IMM', imm=off, op='PASSY', w=['MARL']),
            W(rd=True, force=True, mdr_data=[dst])]

def hid_write_from(off, src):
    return [W(y='IMM', imm=HID_REGS, op='PASSY', w=['MARH']),
            W(y='IMM', imm=off, op='PASSY', w=['MARL']),
            W(x=src, op='PASSX', w=['MDRL']),
            W(wr='L', force=True)]

# ---------------------------------------------------------------- main table
def jr_body():
    return imm8() + [W(x='MDRL', op='PASSX', sh='SEXT', w=['MDRH']),
                     W(x='PCL', y='MDRL', op='ADD', w=['PCL', 'MARL'], ucf='alu'),
                     FETCH(x='PCH', y='MDRH', op='ADCU', w=['PCH', 'MARH'])]

def jp_body():
    return [W(rd=True, mdr_data=['MDRL'], x='MARL', op='INC', w=['MARL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH']),
            W(rd=True, mdr_data=['MDRH'])] + jump_to_mdr()

def call_body():
    return [W(rd=True, mdr_data=['MDRL'], x='MARL', op='INC', w=['MARL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH']),
            W(rd=True, mdr_data=['MDRH'], x='MARL', op='INC', w=['MARL', 'PCL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH', 'PCH']),
            W(x='MDRL', op='PASSX', w=['TDRL']),
            W(x='MDRH', op='PASSX', w=['TDRH'])] + push16('PCH', 'PCL') + [
            W(x='TDRL', op='PASSX', w=['PCL', 'MARL']),
            FETCH(x='TDRH', op='PASSX', w=['PCH', 'MARH'])]

def ret_body():
    return pop16() + jump_to_mdr()

def ex_sp(lo, hi):
    """EX (SP),lo/hi - leaves new values in lo/hi; last word FETCH"""
    return mar_from('SPL', 'SPH') + [
        W(rd=True, mdr_data=['MDRL']), W(x='MDRL', op='PASSX', w=['TDRL']),
        W(x=lo, op='PASSX', w=['MDRL']), W(wr='L'),
        W(x='TDRL', op='PASSX', w=[lo])] + mar_inc() + [
        W(rd=True, mdr_data=['MDRL']), W(x='MDRL', op='PASSX', w=['TDRL']),
        W(x=hi, op='PASSX', w=['MDRL']), W(wr='L'),
        FETCH(x='TDRL', op='PASSX', w=[hi], mar_pc=True)]

def daa():
    t = uid('daa')
    return [W(y='IMM', imm=0, op='PASSY', w=['TDRH']),
            W(x='GH', y='IMM', imm=0x10, op='AND', uzf='alu'),
            W(next=('b', 'ZF', t + 'six', True, True)),               # H set
            W(x='AL', y='IMM', imm=0x0F, op='AND', w=['MDRL']),
            W(x='MDRL', y='IMM', imm=10, op='SUB', ucf='alu'),
            W(next=('b', 'CF', t + 'hi', False, True)),               # low nibble < 10
            L(t + 'six'), W(y='IMM', imm=0x06, op='PASSY', w=['TDRH']),
            L(t + 'hi'), W(next=('b', 'CF', t + 's60')),
            W(x='AL', y='IMM', imm=0x9A, op='SUB', ucf='alu'),
            W(next=('b', 'CF', t + 'fin', False, True)),
            L(t + 's60'), W(x='TDRH', y='IMM', imm=0x60, op='ADD', w=['TDRH']),
            W(y='IMM', imm=0x02, op='PASSY', cf='z1'),
            L(t + 'fin'), W(x='AL', op='PASSX', w=['MDRH']),
            W(x='GH', y='IMM', imm=0x02, op='AND', uzf='alu'),
            W(next=('b', 'ZF', t + 'sub', True, True)),
            W(x='AL', y='TDRH', op='ADD', w=['AL', 'MARL'], zf='alu', sf='z7', next=('j', t + 'h')),
            L(t + 'sub'), W(x='AL', y='TDRH', op='SUB', w=['AL', 'MARL'], zf='alu', sf='z7'),
            L(t + 'h'), W(x='AL', y='MDRH', op='XOR', w=['TDRL']),
            W(x='TDRL', y='IMM', imm=0x10, op='AND', w=['TDRL']),
            W(x='GH', y='IMM', imm=0x02, op='AND', w=['GH']),
            W(x='GH', y='TDRL', op='OR', w=['GH'])] + plook_nogh(HID_TAB_OR)

def main_routine(op):
    hi3, mid, lo3 = op >> 6, (op >> 3) & 7, op & 7
    t = uid('m%02X' % op)
    if op == 0x00: return None
    if op == 0x76:                                   # HALT
        return [L(t + 'h'), W(next=('b', 'INTPEND', t + 'h', True)), FETCH()]
    if hi3 == 1:                                     # LD r,r'
        d, s = mid, lo3
        if d == 6: return [W(x=R[s], op='PASSX', w=['MDRL'])] + mar_from('DL', 'DH') + [W(wr='L'), FETCH(mar_pc=True)]
        if s == 6: return mar_from('DL', 'DH') + [W(rd=True, mdr_data=['MDRL'], mar_pc=True), FETCH(x='MDRL', op='PASSX', w=[R[d]])]
        return [FETCH(x=R[s], op='PASSX', w=[R[d]])]
    if hi3 == 2: return alu(mid, operand(lo3))
    if hi3 == 3 and lo3 == 6: return alu(mid, operand('imm'))
    if hi3 == 0:
        if lo3 == 6:                                 # LD r,n
            if mid == 6: return imm8() + mar_from('DL', 'DH') + [W(wr='L'), FETCH(mar_pc=True)]
            return imm8() + [FETCH(x='MDRL', op='PASSX', w=[R[mid]])]
        if lo3 in (4, 5):                            # INC / DEC
            if mid == 6: return incdec_mem(lo3 == 5, mar_from('DL', 'DH'))
            return incdec8(R[mid], lo3 == 5)
        rp = mid >> 1; lo, hi = RP[rp]
        if lo3 == 1:
            if mid & 1 == 0: return imm16() + [W(x='MDRL', op='PASSX', w=[lo]), FETCH(x='MDRH', op='PASSX', w=[hi])]
            return add16('DL', 'DH', lo, hi)
        if lo3 == 3:
            ws = (inc16 if mid & 1 == 0 else dec16)(lo, hi)
            ws[-1] = dict(ws[-1], next='fetch')
            return ws
        if lo3 == 2:
            if mid in (0, 2): return [W(x='AL', op='PASSX', w=['MDRL'])] + mar_from(lo, hi) + [W(wr='L'), FETCH(mar_pc=True)]
            if mid in (1, 3): return mar_from(lo, hi) + [W(rd=True, mdr_data=['MDRL'], mar_pc=True), FETCH(x='MDRL', op='PASSX', w=['AL'])]
            if mid == 4: return ld_nn_rr('DL', 'DH')
            if mid == 5: return ld_rr_nn('DL', 'DH')
            if mid == 6: return imm16() + mar_from('MDRL', 'MDRH') + [W(x='AL', op='PASSX', w=['MDRL']), W(wr='L'), FETCH(mar_pc=True)]
            if mid == 7: return imm16() + mar_from('MDRL', 'MDRH') + [W(rd=True, mdr_data=['MDRL'], mar_pc=True), FETCH(x='MDRL', op='PASSX', w=['AL'])]
        if lo3 == 0:
            if mid == 0: return [FETCH()]                                  # NOP (never reached)
            if mid == 1:                                                   # EX AF,AF'
                return pack_f('TDRL') + unpack_f('GL') + [
                    W(x='TDRL', op='PASSX', w=['GL']), W(x='AL', op='PASSX', w=['TDRH']),
                    W(x='AH', op='PASSX', w=['AL']), FETCH(x='TDRH', op='PASSX', w=['AH'])]
            if mid == 2:                                                   # DJNZ
                return [W(x='BH', op='DEC', w=['BH'], uzf='alu'),
                        W(next=('b', 'ZF', t + 'nj', False, True))] + jr_body() + [L(t + 'nj')] + skipn(1)
            if mid == 3: return jr_body()                                  # JR e
            return [cond_br(mid - 4, t + 'go')] + skipn(1) + [L(t + 'go')] + jr_body()   # JR cc
        if lo3 == 7:
            if mid == 0: return [W(x='AL', op='PASSX', sh='L', shin='a7', w=['AL'], cf='a7'), FETCH(**hn(0, 0))]
            if mid == 1: return [W(x='AL', op='PASSX', sh='R', shin='a0', w=['AL'], cf='a0'), FETCH(**hn(0, 0))]
            if mid == 2: return [W(x='AL', op='PASSX', sh='L', shin='cf', w=['AL'], cf='a7'), FETCH(**hn(0, 0))]
            if mid == 3: return [W(x='AL', op='PASSX', sh='R', shin='cf', w=['AL'], cf='a0'), FETCH(**hn(0, 0))]
            if mid == 4: return daa()
            if mid == 5: return [W(x='AL', op='NOTX', w=['AL']), FETCH(x='GH', y='IMM', imm=0x12, op='OR', w=['GH'])]  # CPL
            if mid == 6: return [W(y='IMM', imm=0x02, op='PASSY', cf='z1'), FETCH(**hn(0, 0))]                  # SCF
            if mid == 7:                                                                                          # CCF
                return [W(next=('b', 'CF', t + 'c1')), W(y='IMM', imm=0x00, op='PASSY', w=['GH'], next=('j', t + 'cc')),
                        L(t + 'c1'), W(y='IMM', imm=0x10, op='PASSY', w=['GH']),
                        L(t + 'cc'), FETCH(x='MSWH', op='NOTX', cf='z1')]
    # hi3 == 3
    if lo3 == 0: return [cond_br(mid, t + 'go'), FETCH(), L(t + 'go')] + ret_body()
    if lo3 == 1:
        if mid & 1 == 0:
            rp = mid >> 1
            if rp == 3:                                                     # POP AF
                return pop16() + unpack_f('MDRL') + [FETCH(x='MDRH', op='PASSX', w=['AL'], mar_pc=True)]
            lo, hi = RP[rp]
            return pop16() + [W(x='MDRL', op='PASSX', w=[lo]), FETCH(x='MDRH', op='PASSX', w=[hi], mar_pc=True)]
        if mid == 1: return ret_body()                                      # RET
        if mid == 3: return exx()                                           # EXX
        if mid == 5: return [W(x='DL', op='PASSX', w=['PCL', 'MARL']), FETCH(x='DH', op='PASSX', w=['PCH', 'MARH'])]  # JP (HL)
        if mid == 7: return [W(x='DL', op='PASSX', w=['SPL']), FETCH(x='DH', op='PASSX', w=['SPH'])]              # LD SP,HL
    if lo3 == 2: return [cond_br(mid, t + 'go')] + skipn(2) + [L(t + 'go')] + jp_body()
    if lo3 == 3:
        if mid == 0: return jp_body()
        if mid == 1: return cb_prefix()
        if mid == 2: return imm8() + io_out('MDRL', 'AL', t) + [FETCH(mar_pc=True)]          # OUT (n),A
        if mid == 3: return imm8() + io_in('MDRL', t) + [FETCH(x='MDRL', op='PASSX', w=['AL'], mar_pc=True)]  # IN A,(n)
        if mid == 4: return ex_sp('DL', 'DH')
        if mid == 5: return [W(x='CL', op='PASSX', w=['TDRL']), W(x='DL', op='PASSX', w=['CL']),
                             W(x='TDRL', op='PASSX', w=['DL']), W(x='CH', op='PASSX', w=['TDRL']),
                             W(x='DH', op='PASSX', w=['CH']), FETCH(x='TDRL', op='PASSX', w=['DH'])]
        if mid == 6: return [FETCH(x='MSWL', y='IMM', imm=0xBD, op='AND', w=['MSWL'])]   # DI
        if mid == 7: return [FETCH(x='MSWL', y='IMM', imm=0x42, op='OR', w=['MSWL'])]    # EI
    if lo3 == 4: return [cond_br(mid, t + 'go')] + skipn(2) + [L(t + 'go')] + call_body()
    if lo3 == 5:
        if mid & 1 == 0:
            rp = mid >> 1
            if rp == 3: return pack_f('TDRL') + push16('AL', 'TDRL') + [FETCH(mar_pc=True)]
            lo, hi = RP[rp]
            return push16(hi, lo) + [FETCH(mar_pc=True)]
        if mid == 1: return call_body()
        if mid == 3: return index_prefix('SIL', 'SIH', True)              # DD
        if mid == 5: return ed_prefix()
        if mid == 7: return index_prefix('DIL', 'DIH', False)             # FD
    if lo3 == 7:
        return push16('PCH', 'PCL') + [W(y='IMM', imm=mid * 8, op='PASSY', w=['PCL', 'MARL']),
                                       FETCH(y='IMM', imm=0, op='PASSY', w=['PCH', 'MARH'])]
    raise ValueError('%02X' % op)

def ld_nn_rr(lo, hi):
    return imm16() + mar_from('MDRL', 'MDRH') + [W(x=lo, op='PASSX', w=['MDRL']), W(wr='L')] + mar_inc() + \
           [W(x=hi, op='PASSX', w=['MDRL']), W(wr='L'), FETCH(mar_pc=True)]

def ld_rr_nn(lo, hi):
    return imm16() + mar_from('MDRL', 'MDRH') + [W(rd=True, mdr_data=['MDRL'])] + mar_inc() + \
           [W(rd=True, mdr_data=['MDRH'], mar_pc=True), W(x='MDRL', op='PASSX', w=[lo]), FETCH(x='MDRH', op='PASSX', w=[hi])]

def exx():
    out = [W(y='IMM', imm=HID_REGS, op='PASSY', w=['MARH'])]
    for i, r in enumerate(['BH', 'BL', 'CH', 'CL', 'DH', 'DL']):
        out += [W(y='IMM', imm=i, op='PASSY', w=['MARL']),
                W(rd=True, force=True, mdr_data=['MDRL']),
                W(x=r, op='PASSX', w=['MDRH']),
                W(wr='H', force=True),
                W(x='MDRL', op='PASSX', w=[r])]
    return out + [FETCH(mar_pc=True)]

def prefix_fetch(esc, extra=None):
    d = dict(x='MARH', op='ADDU', w=['MARH', 'PCH'], next=('ir',) + esc)
    if extra: d.update(extra)
    return [W(rd=True, ir=True, x='MARL', op='INC', w=['MARL', 'PCL'], ucf='alu'), W(**d)]

def cb_prefix():
    return prefix_fetch(CB, {'uzf': 'zero'})          # uZF = 0: operand (HL)

def ed_prefix():
    return prefix_fetch(ED)

def index_prefix(lo, hi, is_ix):
    t = uid('ix')
    return [W(rd=True, ir=True, mdr_data=['MDRL'], x='MARL', op='INC', w=['MARL', 'PCL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH', 'PCH']),
            W(x=lo, op='PASSX', w=['BPL']),
            W(x=hi, op='PASSX', w=['BPH']),
            W(x='MSWL', y='IMM', imm=0x80 if is_ix else 0x7F, op='OR' if is_ix else 'AND', w=['MSWL']),
            W(x='MDRL', op='PASSX', uzf='alu'),
            W(next=('b', 'ZF', t + 'nop', False, True)),
            W(next=('ir',) + IDX),
            L(t + 'nop'), FETCH()]

# ---------------------------------------------------------------- CB table
SHIFTS = [('L', 'a7', 'a7'), ('R', 'a0', 'a0'), ('L', 'cf', 'a7'), ('R', 'cf', 'a0'),
          ('L', '0', 'a7'), ('R', 'a7', 'a0'), ('L', '1', 'a7'), ('R', '0', 'a0')]  # RLC RRC RL RR SLA SRA SLL SRL

def cb_routine(op):
    grp, b, r = op >> 6, (op >> 3) & 7, op & 7
    t = uid('cb%02X' % op)
    if r != 6:
        reg = R[r]
        if grp == 0:
            sh, shin, cf = SHIFTS[b]
            return [W(x=reg, op='PASSX', sh=sh, shin=shin, w=[reg, 'MARL'], cf=cf, zf='alu', sf='z7')] + plook(HID_TAB_OR)
        if grp == 1:
            return [W(x=reg, y='IMM', imm=1 << b, op='AND', w=['MARL'], zf='alu', sf='z7')] + plook(HID_TAB_AND)
        if grp == 2: return [FETCH(x=reg, y='IMM', imm=(~(1 << b)) & 0xFF, op='AND', w=[reg])]
        return [FETCH(x=reg, y='IMM', imm=1 << b, op='OR', w=[reg])]
    # (HL) or (IX+d) (uZF = 1: address already in TDR)
    pro = [W(next=('b', 'ZF', t + 'a', False, True)),
           W(x='DL', op='PASSX', w=['TDRL']), W(x='DH', op='PASSX', w=['TDRH']),
           L(t + 'a'), W(x='TDRL', op='PASSX', w=['MARL']), W(x='TDRH', op='PASSX', w=['MARH']),
           W(rd=True, mdr_data=['MDRL'])]
    if grp == 0:
        sh, shin, cf = SHIFTS[b]
        return pro + [W(x='MDRL', op='PASSX', sh=sh, shin=shin, w=['MDRL'], cf=cf, zf='alu', sf='z7'),
                      W(wr='L'), W(x='MDRL', op='PASSX', w=['MARL'])] + plook(HID_TAB_OR)
    if grp == 1:
        return pro + [W(x='MDRL', y='IMM', imm=1 << b, op='AND', w=['MARL'], zf='alu', sf='z7')] + plook(HID_TAB_AND)
    m = (~(1 << b)) & 0xFF if grp == 2 else 1 << b
    return pro + [W(x='MDRL', y='IMM', imm=m, op='AND' if grp == 2 else 'OR', w=['MDRL']),
                  W(wr='L'), FETCH(mar_pc=True)]

# ---------------------------------------------------------------- ED table
def ed_routine(op):
    hi3, mid, lo3 = op >> 6, (op >> 3) & 7, op & 7
    t = uid('ed%02X' % op)
    if hi3 == 1:
        if lo3 == 0:                                                     # IN r,(C)
            dst = [] if mid == 6 else [R[mid]]
            return io_in('BL', t) + [W(x='MDRL', op='PASSX', w=dst + ['MARL'], zf='alu', sf='z7')] + plook(HID_TAB_OR)
        if lo3 == 1:                                                     # OUT (C),r
            if mid == 6:
                return [W(y='IMM', imm=0, op='PASSY', w=['TDRH'])] + io_out('BL', 'TDRH', t) + [FETCH(mar_pc=True)]
            return io_out('BL', R[mid], t) + [FETCH(mar_pc=True)]
        rp = mid >> 1; lo, hi = RP[rp]
        if lo3 == 2: return adcsbc16(lo, hi, (mid & 1) == 0)             # SBC HL,rr / ADC HL,rr
        if lo3 == 3:
            if mid & 1 == 0: return ld_nn_rr(lo, hi)
            return ld_rr_nn(lo, hi)
        if lo3 == 4:                                                     # NEG
            return [W(x='AL', op='PASSX', w=['MDRL']), W(y='IMM', imm=0, op='PASSY', w=['TDRL']),
                    W(x='TDRL', y='MDRL', op='XOR', w=['TDRH']),
                    W(x='TDRL', y='MDRL', op='SUB', w=['AL', 'TDRL'], zf='alu', sf='z7', cf='alu', of='alu'),
                    W(x='TDRH', y='TDRL', op='XOR', w=['TDRH']),
                    W(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH']),
                    FETCH(x='GH', y='IMM', imm=0x02, op='OR', w=['GH'])]
        if lo3 == 5:                                                     # RETN / RETI: IFF1 <- IFF2
            return [W(x='MSWL', y='IMM', imm=0x40, op='AND', uzf='alu'),
                    W(next=('b', 'ZF', t + 'c', False, True)),
                    W(x='MSWL', y='IMM', imm=0x02, op='OR', w=['MSWL'], next=('j', t + 'r')),
                    L(t + 'c'), W(x='MSWL', y='IMM', imm=0xFD, op='AND', w=['MSWL']),
                    L(t + 'r')] + ret_body()
        if lo3 == 6:                                                     # IM 0/1/2
            m = {0: 0, 1: 0, 2: 1, 3: 2, 4: 0, 5: 0, 6: 1, 7: 2}[mid]
            return [W(y='IMM', imm=HID_REGS, op='PASSY', w=['MARH']), W(y='IMM', imm=8, op='PASSY', w=['MARL']),
                    W(y='IMM', imm=m, op='PASSY', w=['MDRL']), W(wr='L', force=True), FETCH(mar_pc=True)]
        if lo3 == 7:
            if mid == 0: return hid_write_from(6, 'AL') + [FETCH(mar_pc=True)]          # LD I,A
            if mid == 1: return hid_write_from(7, 'AL') + [FETCH(mar_pc=True)]          # LD R,A
            if mid in (2, 3):                                                          # LD A,I / LD A,R
                out = hid_read(6 + (mid - 2)) + [
                    W(x='MDRL', op='PASSX', w=['AL'], zf='alu', sf='z7')]
                if mid == 3:
                    out += [W(x='MDRL', op='INC', w=['MDRL']), W(wr='L', force=True)]
                return out + [hn(0, 0),
                              W(x='MSWL', y='IMM', imm=0x40, op='AND', uzf='alu'),
                              W(next=('b', 'ZF', t + 'p0', False, True)),
                              FETCH(y='IMM', imm=0x08, op='PASSY', of='z3', mar_pc=True),
                              L(t + 'p0'), FETCH(y='IMM', imm=0x00, op='PASSY', of='z3', mar_pc=True)]
            if mid == 4: return rxd(False, t)                                         # RRD
            if mid == 5: return rxd(True, t)                                          # RLD
            return [FETCH()]                                                           # ED 77 / 7F
    if hi3 == 2 and mid >= 4 and lo3 <= 3:
        return block(mid, lo3, t)
    return [FETCH()]                                                     # undefined: NOP

def rxd(left, t):
    """RLD / RRD : A and (HL) nibbles"""
    out = mar_from('DL', 'DH') + [W(rd=True, mdr_data=['MDRL'])]
    if left:   # (HL) <- (HL)<<4 | A.lo ; A.lo <- (HL).hi
        out += [W(x='MDRL', y='IMM', imm=0xF0, op='AND', w=['TDRL']),          # old hi nibble
                W(x='MDRL', op='PASSX', sh='L', shin='0', w=['MDRL']),
                W(x='MDRL', op='PASSX', sh='L', shin='0', w=['MDRL']),
                W(x='MDRL', op='PASSX', sh='L', shin='0', w=['MDRL']),
                W(x='MDRL', op='PASSX', sh='L', shin='0', w=['MDRL']),
                W(x='AL', y='IMM', imm=0x0F, op='AND', w=['TDRH']),
                W(x='MDRL', y='TDRH', op='OR', w=['MDRL']),
                W(wr='L'),
                W(x='TDRL', op='PASSX', sh='R', shin='0', w=['TDRL']),
                W(x='TDRL', op='PASSX', sh='R', shin='0', w=['TDRL']),
                W(x='TDRL', op='PASSX', sh='R', shin='0', w=['TDRL']),
                W(x='TDRL', op='PASSX', sh='R', shin='0', w=['TDRL'])]
    else:      # (HL) <- A.lo<<4 | (HL)>>4 ; A.lo <- (HL).lo
        out += [W(x='MDRL', y='IMM', imm=0x0F, op='AND', w=['TDRL']),          # old lo nibble
                W(x='MDRL', op='PASSX', sh='R', shin='0', w=['MDRL']),
                W(x='MDRL', op='PASSX', sh='R', shin='0', w=['MDRL']),
                W(x='MDRL', op='PASSX', sh='R', shin='0', w=['MDRL']),
                W(x='MDRL', op='PASSX', sh='R', shin='0', w=['MDRL']),
                W(x='AL', op='PASSX', sh='L', shin='0', w=['TDRH']),
                W(x='TDRH', op='PASSX', sh='L', shin='0', w=['TDRH']),
                W(x='TDRH', op='PASSX', sh='L', shin='0', w=['TDRH']),
                W(x='TDRH', op='PASSX', sh='L', shin='0', w=['TDRH']),
                W(x='MDRL', y='TDRH', op='OR', w=['MDRL']),
                W(wr='L')]
    return out + [W(x='AL', y='IMM', imm=0xF0, op='AND', w=['AL']),
                  W(x='AL', y='TDRL', op='OR', w=['AL', 'MARL'], zf='alu', sf='z7')] + plook(HID_TAB_OR)

def block(mid, kind, t):
    inc = (mid & 1) == 0                 # A0..A3 / B0..B3 increment, A8.. / B8.. decrement
    rep = mid >= 6
    hl = inc16('DL', 'DH') if inc else dec16('DL', 'DH')
    if kind == 0:                                                        # LDI / LDD / LDIR / LDDR
        out = mar_from('DL', 'DH') + [W(rd=True, mdr_data=['MDRL'])] + mar_from('CL', 'CH') + [W(wr='L')] + \
              hl + (inc16('CL', 'CH') if inc else dec16('CL', 'CH')) + dec16('BL', 'BH') + \
              [hn(0, 0)] + bc_nonzero_to_pv(t)
        if rep: out += [W(next=('b', 'ZF', t + 'end', False, True))] + pc_minus2()
        return out + [L(t + 'end'), FETCH(mar_pc=True)]
    if kind == 1:                                                        # CPI / CPD / CPIR / CPDR
        out = mar_from('DL', 'DH') + [W(rd=True, mdr_data=['MDRL']),
                                      W(x='AL', y='MDRL', op='XOR', w=['TDRH']),
                                      W(x='AL', y='MDRL', op='SUB', w=['TDRL'], zf='alu', sf='z7'),
                                      W(x='TDRH', y='TDRL', op='XOR', w=['TDRH']),
                                      W(x='TDRH', y='IMM', imm=0x10, op='AND', w=['GH']),
                                      W(x='GH', y='IMM', imm=0x02, op='OR', w=['GH'])] + \
              hl + dec16('BL', 'BH') + bc_nonzero_to_pv(t)
        if rep: out += [W(next=('b', 'ZF', t + 'end', False, True)),   # BC == 0
                        W(next=('b', 'ZF', t + 'end'))] + pc_minus2()    # A == (HL)
        return out + [L(t + 'end'), FETCH(mar_pc=True)]
    if kind == 2:                                                        # INI / IND / INIR / INDR
        out = io_in('BL', t) + mar_from('DL', 'DH') + [W(wr='L')] + hl + [
            W(x='BH', op='DEC', w=['BH'], zf='alu', sf='z7'), hn(0, 1)]
        if rep: out += [W(next=('b', 'ZF', t + 'end'))] + pc_minus2()
        return out + [L(t + 'end'), FETCH(mar_pc=True)]
    # OUTI / OUTD / OTIR / OTDR
    out = [W(x='BH', op='DEC', w=['BH'], zf='alu', sf='z7')] + mar_from('DL', 'DH') + \
          [W(rd=True, mdr_data=['MDRL']), W(x='MDRL', op='PASSX', w=['TDRH'])] + \
          io_out('BL', 'TDRH', t) + hl + [hn(0, 1)]
    if rep: out += [W(next=('b', 'ZF', t + 'end'))] + pc_minus2()
    return out + [L(t + 'end'), FETCH(mar_pc=True)]

# ---------------------------------------------------------------- DD / FD table
def wb_index(lo, hi, mar_pc=False):
    t = uid('wb')
    kw = {'mar_pc': True} if mar_pc else {}
    return [W(next=('b', 'DIR', t + 'ix')),
            W(x=lo, op='PASSX', w=['DIL']), FETCH(x=hi, op='PASSX', w=['DIH'], **kw),
            L(t + 'ix'),
            W(x=lo, op='PASSX', w=['SIL']), FETCH(x=hi, op='PASSX', w=['SIH'], **kw)]

def idx_mar():
    """MAR <- index + d (d read from the instruction)"""
    return imm8() + [W(x='MDRL', op='PASSX', sh='SEXT', w=['MDRH']),
                     W(x='BPL', y='MDRL', op='ADD', w=['MARL'], ucf='alu'),
                     W(x='BPH', y='MDRH', op='ADCU', w=['MARH'])]

def idx_tdr():
    return imm8() + [W(x='MDRL', op='PASSX', sh='SEXT', w=['MDRH']),
                     W(x='BPL', y='MDRL', op='ADD', w=['TDRL'], ucf='alu'),
                     W(x='BPH', y='MDRH', op='ADCU', w=['TDRH'])]

def idx_routine(op):
    """routine for DD/FD + op, or None when the prefix does not change op"""
    hi3, mid, lo3 = op >> 6, (op >> 3) & 7, op & 7
    t = uid('ix%02X' % op)
    if op in (0x09, 0x19, 0x29, 0x39):
        sl, sh = {0: ('BL', 'BH'), 1: ('CL', 'CH'), 2: ('BPL', 'BPH'), 3: ('SPL', 'SPH')}[mid >> 1]
        return nofetch(add16('BPL', 'BPH', sl, sh)) + wb_index('BPL', 'BPH')
    if op == 0x21: return imm16() + wb_index('MDRL', 'MDRH')
    if op == 0x22: return ld_nn_rr('BPL', 'BPH')
    if op == 0x2A: return nofetch(ld_rr_nn('BPL', 'BPH')) + wb_index('BPL', 'BPH')
    if op == 0x23: return inc16('BPL', 'BPH') + wb_index('BPL', 'BPH')
    if op == 0x2B: return dec16('BPL', 'BPH') + wb_index('BPL', 'BPH')
    if op in (0x24, 0x25, 0x2C, 0x2D):
        r = 'BPH' if op < 0x28 else 'BPL'
        return nofetch(incdec8(r, lo3 == 5)) + wb_index('BPL', 'BPH')
    if op in (0x26, 0x2E):
        r = 'BPH' if op == 0x26 else 'BPL'
        return imm8() + [W(x='MDRL', op='PASSX', w=[r])] + wb_index('BPL', 'BPH')
    if op in (0x34, 0x35): return incdec_mem(op == 0x35, idx_mar())
    if op == 0x36:
        return idx_tdr() + imm8() + mar_from('TDRL', 'TDRH') + [W(wr='L'), FETCH(mar_pc=True)]
    if hi3 == 1 and op != 0x76:
        d, s = mid, lo3
        if s == 6: return idx_mar() + [W(rd=True, mdr_data=['MDRL'], mar_pc=True), FETCH(x='MDRL', op='PASSX', w=[R[d]])]
        if d == 6: return idx_mar() + [W(x=R[s], op='PASSX', w=['MDRL']), W(wr='L'), FETCH(mar_pc=True)]
        if d in (4, 5) or s in (4, 5):
            w = [W(x=RI[s], op='PASSX', w=[RI[d]])]
            if d in (4, 5): return w + wb_index('BPL', 'BPH')
            return [FETCH(**w[0])]
        return None
    if hi3 == 2:
        if lo3 == 6: return alu(mid, idx_mar() + [W(rd=True, mdr_data=['MDRL'], mar_pc=True)])
        if lo3 in (4, 5): return alu(mid, operand(lo3, RI))
        return None
    if op == 0xCB:
        return idx_tdr() + [W(rd=True, ir=True, x='MARL', op='INC', w=['MARL', 'PCL'], ucf='alu'),
                            W(x='MARH', op='ADDU', w=['MARH', 'PCH']),
                            W(y='IMM', imm=0, op='PASSY', uzf='alu', next=('ir',) + CB)]
    if op == 0xE1: return pop16() + wb_index('MDRL', 'MDRH', mar_pc=True)
    if op == 0xE3: return nofetch(ex_sp('BPL', 'BPH')) + wb_index('BPL', 'BPH')
    if op == 0xE5: return push16('BPH', 'BPL') + [FETCH(mar_pc=True)]
    if op == 0xE9: return [W(x='BPL', op='PASSX', w=['PCL', 'MARL']), FETCH(x='BPH', op='PASSX', w=['PCH', 'MARH'])]
    if op == 0xF9: return [W(x='BPL', op='PASSX', w=['SPL']), FETCH(x='BPH', op='PASSX', w=['SPH'])]
    return None

# ---------------------------------------------------------------- system routines
FETCH_WORDS = [W(rd=True, ir=True, x='MARL', op='INC', w=['MARL', 'PCL'], ucf='alu', comment='fetch'),
               W(x='MARH', op='ADDU', w=['MARH', 'PCH'], next=('ir',) + MAIN)]

DMA_WORDS = {13: '04004020f40000f08fffff47c00100',
             14: '0138c000000000f08fffff47c00000',
             15: '02004020dc0000f08fffff47c0fe00'}
BLANK_WORD = '0000c000000000f08fffff47c00000'

def trap_words():
    t = 'trap_'
    return [W(next=('b', 'DMA', -19), w=['INTVEC'], comment='trap: DMA, interrupt or ED 00'),
            W(next=('b', 'INTPEND', t + 'int')),
            FETCH(),                                                       # ED 00 = NOP
            L(t + 'int'),
            W(x='MSWL', y='IMM', imm=0xBD, op='AND', w=['MSWL'], int_ack=True)] + \
           push16('PCH', 'PCL') + [W(y='IMM', imm=0x38, op='PASSY', w=['PCL', 'MARL']),
                                   FETCH(y='IMM', imm=0, op='PASSY', w=['PCH', 'MARH'])]

def reset_words():
    t = 'rst_'
    return [
        W(y='IMM', imm=0x00, op='PASSY', w=['MSWL'], comment='reset'),
        W(y='IMM', imm=0x01, op='PASSY', w=['PTB']),
        W(y='IMM', imm=0x00, op='PASSY', w=['MARL', 'MARH', 'TDRL', 'MASKS', 'GL', 'GH']),
        L(t + 'pt'),
        W(x='TDRL', y='IMM', imm=0xE0, op='OR', w=['MDRL']),
        W(y='IMM', imm=0x31, op='PASSY', w=['MDRH']),
        W(pt_we=True),                                                  # table 0: bank 60-63 (frames 1E0h+)
        W(x='TDRL', op='PASSX', w=['MDRL']),
        W(y='IMM', imm=0x38, op='PASSY', w=['MDRH']),
        W(pt_we=True, force=True),                                      # table 1: I/O-space identity
        W(x='TDRL', op='INC', w=['TDRL']),
        W(x='MARH', y='IMM', imm=8, op='ADD', w=['MARH'], uzf='alu'),
        W(next=('b', 'ZF', t + 'pt', True, True)),
        W(y='IMM', imm=0x08, op='PASSY', w=['MSWL']),                   # paging on
        W(y='IMM', imm=0x00, op='PASSY', w=['MARL', 'MARH']),
        L(t + 'cp'),
        W(rd=True, force=True, mdr_data=['MDRL']),                      # boot EPROM -> RAM 0000-7FFF
        W(wr='L'),
        W(x='MARL', op='INC', w=['MARL'], ucf='alu'),
        W(x='MARH', op='ADDU', w=['MARH'], usf='z7'),
        W(next=('b', 'SF', t + 'cp', True, True)),
        W(y='IMM', imm=0x00, op='PASSY', w=['MARH', 'MARL']),
        W(y='IMM', imm=0xFF, op='PASSY', w=['MDRL']),
        W(y='IMM', imm=0x37, op='PASSY', w=['MDRH']),
        W(pt_we=True, force=True),                                      # table 1 page 0 = hidden frame 7FFh
        L(t + 'par'),                                                   # parity tables
        W(y='IMM', imm=0x08, op='PASSY', w=['TDRH']),
        W(x='MARL', op='PASSX', w=['MDRH'], uzf='alu'),
        W(next=('b', 'ZF', t + 'pd', False, True)),
        L(t + 'pl'),
        W(x='MDRH', op='PASSX', sh='R', shin='0', w=['MDRH'], uzf='alu', ucf='a0'),
        W(next=('b', 'CF', t + 'pn', True, True)),
        W(x='TDRH', y='IMM', imm=0x08, op='XOR', w=['TDRH']),
        L(t + 'pn'),
        W(next=('b', 'ZF', t + 'pl', True, True)),
        L(t + 'pd'),
        W(x='TDRH', op='PASSX', w=['MDRL']),
        W(wr='L', force=True),
        W(y='IMM', imm=HID_TAB_AND, op='PASSY', w=['MARH']),
        W(x='TDRH', y='IMM', imm=0x10, op='OR', w=['MDRL']),
        W(wr='L', force=True),
        W(y='IMM', imm=HID_TAB_OR, op='PASSY', w=['MARH']),
        W(x='MARL', op='INC', w=['MARL'], uzf='alu'),
        W(next=('b', 'ZF', t + 'par', True, True)),
        W(y='IMM', imm=HID_REGS, op='PASSY', w=['MARH']),               # I = R = IM = 0
        W(y='IMM', imm=0x00, op='PASSY', w=['MDRL']),
        W(y='IMM', imm=6, op='PASSY', w=['MARL']), W(wr='L', force=True),
        W(y='IMM', imm=7, op='PASSY', w=['MARL']), W(wr='L', force=True),
        W(y='IMM', imm=8, op='PASSY', w=['MARL']), W(wr='L', force=True),
        FETCH(y='IMM', imm=0x00, op='PASSY', w=['PCL', 'PCH', 'MARL', 'MARH'])]

# ---------------------------------------------------------------- layout
def count_words(items):
    return sum(1 for it in items if not isinstance(it, tuple))

class Allocator:
    def __init__(self):
        self.used = set()
    def reserve(self, a, n=1):
        for x in range(a, a + n):
            assert x not in self.used, hex(x)
            self.used.add(x)
    def free_run(self, near, minlen=2, avoid=()):
        best = None
        for d in range(1, 64):
            for s in (near + d, near - d):
                if s < 0 or s >= 16384 or s in self.used or s in avoid: continue
                n = 0
                while s + n < 16384 and (s + n) not in self.used and (s + n) not in avoid and n < 64: n += 1
                if n >= minlen:
                    return s, n
        return None

def layout(img, alloc, name, items, entry, window):
    n = count_words(items)
    if n <= window:
        regions = [(entry, entry + window - 1)]
        for a in range(entry, entry + n): alloc.used.add(a)
        img.place(name, items, regions)
        return
    regions = [(entry, entry + window - 1)]
    for a in range(entry, entry + window): alloc.used.add(a)
    remaining = n - (window - 1)
    cur = entry + window - 1
    while remaining > 0:
        r = alloc.free_run(cur)
        assert r, (name, 'sem espaco livre perto de %04X' % cur)
        s, ln = r
        if ln >= remaining:
            regions.append((s, s + remaining - 1)); alloc.reserve(s, remaining); remaining = 0
        else:
            regions.append((s, s + ln - 1)); alloc.reserve(s, ln); remaining -= ln - 1; cur = s + ln - 1
    img.place(name, items, regions)

def build():
    img = Image(); alloc = Allocator()
    routines = []                                    # (name, items, entry)
    for op in range(256):
        m = main_routine(op)
        if m is not None: routines.append(('main%02X' % op, m, op * 64 + 16))
        if op != 0: routines.append(('ed%02X' % op, ed_routine(op), op * 64 + 32))
        routines.append(('cb%02X' % op, cb_routine(op), op * 64 + 48))
        if op != 0:
            ix = idx_routine(op)
            if ix is None: ix = [W(next=('j', '__main'))]
            routines.append(('ix%02X' % op, ix, op * 64))
    # fixed system words
    for a, hx in DMA_WORDS.items():
        w = bytearray.fromhex(hx); w[10] &= 0x7F
        img.words[a] = bytes(w); img.owner[a] = 'dma'; alloc.used.add(a)
    img.place('fetch', FETCH_WORDS, [(0x10, 0x11)]); alloc.used.update((0x10, 0x11))
    # reserve the first word of every entry and all short routines first
    entries = {e for _, _, e in routines} | {0x00, 0x20}
    longr = []
    for name, items, e in routines:
        n = count_words(items)
        if n <= 16:
            for a in range(e, e + n): alloc.reserve(a)
        else:
            longr.append((name, items, e))
            alloc.reserve(e, 16)
    alloc.reserve(0x00, 13); alloc.reserve(0x20, 16)
    # place short routines
    for name, items, e in routines:
        if count_words(items) <= 16:
            if name.startswith('ix') and len(items) == 1 and items[0].get('next') == ('j', '__main'):
                img.words[e] = encode({'next': ('j', 'm')}, e, {'m': e + 16}); img.owner[e] = name
                continue
            img.place(name, items, [(e, e + 15)])
    # long routines, system routines: windows already reserved, continue in free space
    def place_long(name, items, e, window):
        n = count_words(items)
        regions = [(e, e + window - 1)]
        remaining = n - (window - 1); cur = e + window - 1
        while remaining > 0:
            r = alloc.free_run(cur)
            assert r, (name, 'sem espaco livre perto de %04X' % cur)
            s, ln = r
            if ln >= remaining:
                regions.append((s, s + remaining - 1)); alloc.reserve(s, remaining); remaining = 0
            else:
                regions.append((s, s + ln - 1)); alloc.reserve(s, ln); remaining -= ln - 1; cur = s + ln - 1
        img.place(name, items, regions)
    place_long('reset', reset_words(), 0x00, 13)
    place_long('trap', trap_words(), 0x20, 16)
    for name, items, e in longr:
        place_long(name, items, e, 16)
    blank = bytearray.fromhex(BLANK_WORD); blank[10] &= 0x7F
    return img, blank

if __name__ == '__main__':
    out = sys.argv[1]
    img, blank = build()
    R_ = img.roms(blank)
    os.makedirs(out, exist_ok=True)
    for i in range(15): open(os.path.join(out, 'rom%d' % i), 'wb').write(R_[i])
    print('microwords used:', len(img.words))
