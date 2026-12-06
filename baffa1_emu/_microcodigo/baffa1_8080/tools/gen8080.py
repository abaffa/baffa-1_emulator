# Baffa-1: microcode implementing the Intel 8080 instruction set
#
# Register map   A=AL  B=BH C=BL  D=CH E=CL  H=DH L=DL  SP=SP  PC=PC
# Flags          Z, CY, S in MSW_H (ZF, CF, SF); AC kept in MSW_H.OF;
#                P is lazy: GL holds a byte whose parity equals P.
# Dispatch       every opcode enters at IR*64+16 (U_ESCAPE_0 = 1 in the fetch word),
#                so opcode 00 (NOP) lands on the fetch word itself. Each routine may use
#                IR*64+16 .. IR*64+79 (the first 16 words of the next slot are free).
# Memory         reset microcode builds page table 0 (all 32 pages -> RAM frames 0-31)
#                and table 1 (identity map of the I/O space: ROM, low RAM, devices),
#                turns paging on and copies the 32 KB boot ROM to RAM 0000-7FFF.
#                IN/OUT p access FF80h+(p&7Fh) through table 1 (FORCE_USER_PTB).
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from uasm import W, Image

R8 = {0: 'BH', 1: 'BL', 2: 'CH', 3: 'CL', 4: 'DH', 5: 'DL', 7: 'AL'}
RN = 'B C D E H L M A'.split()
RP = {0: ('BL', 'BH'), 1: ('CL', 'CH'), 2: ('DL', 'DH'), 3: ('SPL', 'SPH')}
L = lambda n: ('label', n)

def FETCH(**kw): return W(next='fetch', **kw)

# ---------------------------------------------------------------- building blocks
def imm8(dst='MDRL'):
    """read byte at PC into MDRL/MDRH, PC += 1 (MAR follows PC)"""
    return [W(rd=True, mdr_data=[dst], x='MARL', op='INC', w=['MARL', 'PCL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH', 'PCH'])]

def imm16():
    return imm8('MDRL') + imm8('MDRH')

def mar_from(lo, hi):
    return [W(x=lo, op='PASSX', w=['MARL']), W(x=hi, op='PASSX', w=['MARH'])]

def mar_inc(extra_l=(), extra_h=()):
    return [W(x='MARL', op='INC', w=['MARL'] + list(extra_l), ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH'] + list(extra_h))]

def push_byte_first(src):
    """SP -= 1 ; (SP) <- src"""
    return [W(x='SPL', op='DEC', w=['SPL', 'MARL'], ucf='alu'),
            W(x='SPH', op='SUBU', w=['SPH', 'MARH']),
            W(x=src, op='PASSX', w=['MDRL']),
            W(wr='L')]

def push_byte_next(src):
    return [W(x='MARL', op='DEC', w=['MARL', 'SPL'], ucf='alu'),
            W(x='MARH', op='SUBU', w=['MARH', 'SPH']),
            W(x=src, op='PASSX', w=['MDRL']),
            W(wr='L')]

def push16(hi, lo):
    return push_byte_first(hi) + push_byte_next(lo)

def pop16():
    """MDRL <- (SP), MDRH <- (SP+1), SP += 2"""
    return [W(x='SPL', op='PASSX', w=['MARL']),
            W(x='SPH', op='PASSX', w=['MARH']),
            W(rd=True, mdr_data=['MDRL'], x='MARL', op='INC', w=['MARL', 'SPL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH', 'SPH']),
            W(rd=True, mdr_data=['MDRH'], x='MARL', op='INC', w=['MARL', 'SPL'], ucf='alu'),
            W(x='MARH', op='ADDU', w=['MARH', 'SPH'])]

def jump_to_mdr():
    return [W(x='MDRL', op='PASSX', w=['PCL', 'MARL']),
            FETCH(x='MDRH', op='PASSX', w=['PCH', 'MARH'])]

def skip2():
    """PC += 2 and fetch (MAR == PC on entry)"""
    return [W(x='MARL', y='IMM', imm=2, op='ADD', w=['MARL', 'PCL'], ucf='alu'),
            FETCH(x='MARH', op='ADDU', w=['MARH', 'PCH'])]

def parity_to_tdrh(tag):
    """TDRH <- 04h if GL has even parity (P=1), else 00h. Uses MDRH, uZF, uCF."""
    return [W(y='IMM', imm=4, op='PASSY', w=['TDRH']),
            W(x='GL', op='PASSX', w=['MDRH'], uzf='alu'),
            W(next=('b', 'ZF', tag + 'pd', False, True)),            # already zero -> done
            L(tag + 'pl'),
            W(x='MDRH', op='PASSX', sh='R', shin='0', w=['MDRH'], uzf='alu', ucf='a0'),
            W(next=('b', 'CF', tag + 'pn', True, True)),             # bit was 0 -> no toggle
            W(x='TDRH', y='IMM', imm=4, op='XOR', w=['TDRH']),
            L(tag + 'pn'),
            W(next=('b', 'ZF', tag + 'pl', True, True)),             # more bits -> loop
            L(tag + 'pd')]

# condition test: list of words that branch to label `tgt` when 8080 condition ccc holds
def cond_branch(ccc, tgt, tag):
    if ccc in (0, 1):
        return [W(next=('b', 'ZF', tgt, ccc == 0))]
    if ccc in (2, 3):
        return [W(next=('b', 'CF', tgt, ccc == 2))]
    if ccc in (6, 7):
        return [W(next=('b', 'SF', tgt, ccc == 6))]
    # PO (4) / PE (5)
    return parity_to_tdrh(tag) + [
        W(x='TDRH', y='IMM', imm=4, op='AND', uzf='alu'),
        W(next=('b', 'ZF', tgt, ccc == 5, True))]   # PE: TDRH!=0 ; PO: TDRH==0

def flags_to_tdrl(tag):
    """TDRL <- 8080 PSW flag byte  S Z 0 AC 0 P 1 CY"""
    out = parity_to_tdrh(tag)
    out += [W(x='TDRH', y='IMM', imm=0x02, op='OR', w=['TDRL'])]
    for i, (fl, bit) in enumerate((('SF', 0x80), ('ZF', 0x40), ('OF', 0x10), ('CF', 0x01))):
        out += [W(next=('b', fl, tag + 'f%d' % i, True)),
                W(x='TDRL', y='IMM', imm=bit, op='OR', w=['TDRL']),
                L(tag + 'f%d' % i)]
    return out

# ---------------------------------------------------------------- ALU group
def operand_to_mdrl(src):
    if src == 'imm':
        return imm8()
    if src == 6:
        return mar_from('DL', 'DH') + [W(rd=True, mdr_data=['MDRL'], mar_pc=True)]
    return [W(x=R8[src], op='PASSX', w=['MDRL'])]

def alu_group(op, src):
    pre = operand_to_mdrl(src)
    name = ['ADD', 'ADC', 'SUB', 'SBB', 'ANA', 'XRA', 'ORA', 'CMP'][op]
    if name in ('ADD', 'ADC'):
        return pre + [W(x='AL', y='MDRL', op='XOR', w=['GH']),
                      W(x='AL', y='MDRL', op=name if name == 'ADC' else 'ADD',
                        w=['AL', 'GL', 'TDRL'], zf='alu', sf='z7', cf='alu'),
                      FETCH(x='GH', y='TDRL', op='XOR', sh='R', shin='0', of='z3')]
    if name in ('SUB', 'SBB', 'CMP'):
        dst = ['GL', 'TDRL'] + (['AL'] if name != 'CMP' else [])
        return pre + [W(x='AL', y='MDRL', op='XNOR', w=['GH']),
                      W(x='AL', y='MDRL', op='SBB' if name == 'SBB' else 'SUB',
                        w=dst, zf='alu', sf='z7', cf='alu'),
                      FETCH(x='GH', y='TDRL', op='XOR', sh='R', shin='0', of='z3')]
    if name == 'ANA':
        return pre + [W(x='AL', y='MDRL', op='OR', of='z3'),        # 8080: AC = bit3 of (A|op)
                      FETCH(x='AL', y='MDRL', op='AND', w=['AL', 'GL'], zf='alu', sf='z7', cf='zero')]
    o = {'XRA': 'XOR', 'ORA': 'OR'}[name]
    return pre + [FETCH(x='AL', y='MDRL', op=o, w=['AL', 'GL'], zf='alu', sf='z7', cf='zero', of='zero')]

# ---------------------------------------------------------------- opcode table
def routine(op):
    hi3, mid, lo3 = op >> 6, (op >> 3) & 7, op & 7
    t = 'o%02X_' % op
    if op == 0x00:
        return None                                   # dispatch lands on the fetch word
    if op in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
        return [FETCH()]                              # undocumented NOP
    if op == 0x76:                                    # HLT
        return [L(t + 'h'), W(next=('b', 'INTPEND', t + 'h', True)), FETCH()]
    if hi3 == 1:                                      # MOV
        d, s = mid, lo3
        if d == 6:
            return [W(x=R8[s], op='PASSX', w=['MDRL'])] + mar_from('DL', 'DH') + \
                   [W(wr='L'), FETCH(mar_pc=True)]
        if s == 6:
            return mar_from('DL', 'DH') + [W(rd=True, mdr_data=['MDRL'], mar_pc=True),
                                            FETCH(x='MDRL', op='PASSX', w=[R8[d]])]
        return [FETCH(x=R8[s], op='PASSX', w=[R8[d]])]
    if hi3 == 2:
        return alu_group(mid, lo3)
    if hi3 == 3 and lo3 == 6:
        return alu_group(mid, 'imm')
    if hi3 == 0:
        if lo3 == 6:                                  # MVI
            if mid == 6:
                return imm8() + mar_from('DL', 'DH') + [W(wr='L'), FETCH(mar_pc=True)]
            return imm8() + [FETCH(x='MDRL', op='PASSX', w=[R8[mid]])]
        if lo3 in (4, 5):                             # INR / DCR
            inc = lo3 == 4
            aop, xop = ('INC', 'XOR') if inc else ('DEC', 'XNOR')
            if mid == 6:
                return mar_from('DL', 'DH') + [
                    W(rd=True, mdr_data=['MDRL']),
                    W(x='MDRL', op='PASSX', w=['TDRL']),
                    W(x='MDRL', op=aop, w=['MDRL', 'GL'], zf='alu', sf='z7'),
                    W(wr='L'),
                    FETCH(x='MDRL', y='TDRL', op=xop, sh='R', shin='0', of='z3', mar_pc=True)]
            r = R8[mid]
            return [W(x=r, op='PASSX', w=['TDRL']),
                    W(x=r, op=aop, w=[r, 'GL'], zf='alu', sf='z7'),
                    FETCH(x=r, y='TDRL', op=xop, sh='R', shin='0', of='z3')]
        rp = mid >> 1
        lo, hi = RP[rp]
        if lo3 == 1 and not (mid & 1):                # LXI
            return imm16() + [W(x='MDRL', op='PASSX', w=[lo]), FETCH(x='MDRH', op='PASSX', w=[hi])]
        if lo3 == 1:                                  # DAD
            return [W(x=lo, op='PASSX', w=['MDRL']), W(x=hi, op='PASSX', w=['MDRH']),
                    W(x='DL', y='MDRL', op='ADD', w=['DL'], ucf='alu'),
                    FETCH(x='DH', y='MDRH', op='ADCU', w=['DH'], cf='alu')]
        if lo3 == 3:                                  # INX / DCX
            if not (mid & 1):
                return [W(x=lo, op='INC', w=[lo], ucf='alu'), FETCH(x=hi, op='ADDU', w=[hi])]
            return [W(x=lo, op='DEC', w=[lo], ucf='alu'), FETCH(x=hi, op='SUBU', w=[hi])]
        if lo3 == 2:
            if mid in (0, 2):                         # STAX B / D
                return [W(x='AL', op='PASSX', w=['MDRL'])] + mar_from(lo, hi) + [W(wr='L'), FETCH(mar_pc=True)]
            if mid in (1, 3):                         # LDAX B / D
                return mar_from(lo, hi) + [W(rd=True, mdr_data=['MDRL'], mar_pc=True),
                                           FETCH(x='MDRL', op='PASSX', w=['AL'])]
            if mid == 4:                              # SHLD
                return imm16() + mar_from('MDRL', 'MDRH') + [
                    W(x='DL', op='PASSX', w=['MDRL']), W(wr='L')] + mar_inc() + [
                    W(x='DH', op='PASSX', w=['MDRL']), W(wr='L'), FETCH(mar_pc=True)]
            if mid == 5:                              # LHLD
                return imm16() + mar_from('MDRL', 'MDRH') + [
                    W(rd=True, mdr_data=['MDRL'])] + mar_inc() + [
                    W(rd=True, mdr_data=['MDRH'], mar_pc=True),
                    W(x='MDRL', op='PASSX', w=['DL']), FETCH(x='MDRH', op='PASSX', w=['DH'])]
            if mid == 6:                              # STA
                return imm16() + mar_from('MDRL', 'MDRH') + [
                    W(x='AL', op='PASSX', w=['MDRL']), W(wr='L'), FETCH(mar_pc=True)]
            if mid == 7:                              # LDA
                return imm16() + mar_from('MDRL', 'MDRH') + [
                    W(rd=True, mdr_data=['MDRL'], mar_pc=True), FETCH(x='MDRL', op='PASSX', w=['AL'])]
        if lo3 == 7:
            if mid == 0: return [FETCH(x='AL', op='PASSX', sh='L', shin='a7', w=['AL'], cf='a7')]  # RLC
            if mid == 1: return [FETCH(x='AL', op='PASSX', sh='R', shin='a0', w=['AL'], cf='a0')]  # RRC
            if mid == 2: return [FETCH(x='AL', op='PASSX', sh='L', shin='cf', w=['AL'], cf='a7')]  # RAL
            if mid == 3: return [FETCH(x='AL', op='PASSX', sh='R', shin='cf', w=['AL'], cf='a0')]  # RAR
            if mid == 4: return daa(t)
            if mid == 5: return [FETCH(x='AL', op='NOTX', w=['AL'])]                               # CMA
            if mid == 6: return [FETCH(y='IMM', imm=2, op='PASSY', cf='z1')]                         # STC
            if mid == 7: return [FETCH(x='MSWH', op='NOTX', cf='z1')]                               # CMC
    # hi3 == 3
    if lo3 == 0:                                      # Rcc
        return cond_branch(mid, t + 'go', t) + [FETCH(), L(t + 'go')] + pop16() + jump_to_mdr()
    if lo3 == 1:
        if mid & 1 == 0:                              # POP
            rp = mid >> 1
            if rp == 3:                               # POP PSW
                return pop16() + [
                    W(x='MDRL', op='PASSX', sh='R', shin='a7', cf='a0', sf='z7', of='z3'),
                    W(x='MDRL', y='IMM', imm=0x40, op='ANDNX', zf='alu'),
                    W(x='MDRL', y='IMM', imm=0x04, op='ANDNX', w=['GL']),
                    FETCH(x='MDRH', op='PASSX', w=['AL'], mar_pc=True)]
            lo, hi = RP[rp]
            return pop16() + [W(x='MDRL', op='PASSX', w=[lo]),
                              FETCH(x='MDRH', op='PASSX', w=[hi], mar_pc=True)]
        if mid in (1, 3):                             # RET (D9 = undocumented RET)
            return pop16() + jump_to_mdr()
        if mid == 5:                                  # PCHL
            return [W(x='DL', op='PASSX', w=['PCL', 'MARL']), FETCH(x='DH', op='PASSX', w=['PCH', 'MARH'])]
        if mid == 7:                                  # SPHL
            return [W(x='DL', op='PASSX', w=['SPL']), FETCH(x='DH', op='PASSX', w=['SPH'])]
    if lo3 == 2:                                      # Jcc
        return cond_branch(mid, t + 'go', t) + skip2() + [L(t + 'go')] + jmp_body()
    if lo3 == 3:
        if mid in (0, 1): return jmp_body()           # JMP (CB = undocumented JMP)
        if mid == 2:                                  # OUT
            return imm8() + [W(x='MDRL', y='IMM', imm=0x80, op='OR', w=['MARL']),
                             W(y='IMM', imm=0xFF, op='PASSY', w=['MARH']),
                             W(x='AL', op='PASSX', w=['MDRL']),
                             W(wr='L', force=True),
                             FETCH(mar_pc=True)]
        if mid == 3:                                  # IN
            return imm8() + [W(x='MDRL', y='IMM', imm=0x80, op='OR', w=['MARL']),
                             W(y='IMM', imm=0xFF, op='PASSY', w=['MARH']),
                             W(rd=True, force=True, mdr_data=['MDRL']),      # endereco parado durante o RD de I/O
                             FETCH(x='MDRL', op='PASSX', w=['AL'], mar_pc=True)]
        if mid == 4:                                  # XTHL
            return mar_from('SPL', 'SPH') + [
                W(rd=True, mdr_data=['MDRL']), W(x='MDRL', op='PASSX', w=['TDRL']),
                W(x='DL', op='PASSX', w=['MDRL']), W(wr='L'),
                W(x='TDRL', op='PASSX', w=['DL'])] + mar_inc() + [
                W(rd=True, mdr_data=['MDRL']), W(x='MDRL', op='PASSX', w=['TDRL']),
                W(x='DH', op='PASSX', w=['MDRL']), W(wr='L'),
                FETCH(x='TDRL', op='PASSX', w=['DH'], mar_pc=True)]
        if mid == 5:                                  # XCHG
            return [W(x='CL', op='PASSX', w=['TDRL']), W(x='DL', op='PASSX', w=['CL']),
                    W(x='TDRL', op='PASSX', w=['DL']), W(x='CH', op='PASSX', w=['TDRL']),
                    W(x='DH', op='PASSX', w=['CH']), FETCH(x='TDRL', op='PASSX', w=['DH'])]
        if mid == 6:                                  # DI
            return [FETCH(x='MSWL', y='IMM', imm=0xFD, op='AND', w=['MSWL'])]
        if mid == 7:                                  # EI
            return [FETCH(x='MSWL', y='IMM', imm=0x02, op='OR', w=['MSWL'])]
    if lo3 == 4:                                      # Ccc
        return cond_branch(mid, t + 'go', t) + skip2() + [L(t + 'go')] + call_body()
    if lo3 == 5:
        if mid & 1 == 0:                              # PUSH
            rp = mid >> 1
            if rp == 3:
                return flags_to_tdrl(t) + push16('AL', 'TDRL') + [FETCH(mar_pc=True)]
            lo, hi = RP[rp]
            return push16(hi, lo) + [FETCH(mar_pc=True)]
        return call_body()                            # CALL (DD, ED, FD = undocumented CALL)
    if lo3 == 7:                                      # RST n
        return push16('PCH', 'PCL') + [W(y='IMM', imm=mid * 8, op='PASSY', w=['PCL', 'MARL']),
                                       FETCH(y='IMM', imm=0, op='PASSY', w=['PCH', 'MARH'])]
    raise ValueError('opcode %02X' % op)

def jmp_body():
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

def daa(t):
    return [W(y='IMM', imm=0, op='PASSY', w=['TDRH']),
            W(next=('b', 'OF', t + 'six')),                         # AC set
            W(x='AL', y='IMM', imm=0x0F, op='AND', w=['MDRL']),
            W(x='MDRL', y='IMM', imm=10, op='SUB', ucf='alu'),
            W(next=('b', 'CF', t + 'hi', False, True)),              # low nibble < 10
            L(t + 'six'),
            W(y='IMM', imm=0x06, op='PASSY', w=['TDRH']),
            L(t + 'hi'),
            W(next=('b', 'CF', t + 's60')),                         # CY set
            W(x='AL', y='IMM', imm=0x9A, op='SUB', ucf='alu'),
            W(next=('b', 'CF', t + 'fin', False, True)),             # A < 9Ah
            L(t + 's60'),
            W(x='TDRH', y='IMM', imm=0x60, op='ADD', w=['TDRH']),
            W(y='IMM', imm=0x02, op='PASSY', cf='z1'),
            L(t + 'fin'),
            W(x='AL', y='TDRH', op='XOR', w=['GH']),
            W(x='AL', y='TDRH', op='ADD', w=['AL', 'GL', 'TDRL'], zf='alu', sf='z7'),
            FETCH(x='GH', y='TDRL', op='XOR', sh='R', shin='0', of='z3')]

# ---------------------------------------------------------------- system routines
def fetch_words():
    return [W(rd=True, ir=True, x='MARL', op='INC', w=['MARL', 'PCL'], ucf='alu',
              comment='fetch: IR <- (PC), PC <- PC+1'),
            W(x='MARH', op='ADDU', w=['MARH', 'PCH'], next='ir', comment='dispatch IR*64+16')]

def reset_words():
    t = 'rst_'
    return [
        W(y='IMM', imm=0x00, op='PASSY', w=['MSWL'], comment='reset: status = supervisor, paging off, int off'),
        W(y='IMM', imm=0x01, op='PASSY', w=['PTB'], comment='PTB = 1 (table 1 = I/O space map)'),
        W(y='IMM', imm=0x00, op='PASSY', w=['MARL', 'MARH', 'MDRL', 'MASKS', 'GL', 'GH']),
        L(t + 'pt'),
        W(y='IMM', imm=0x30, op='PASSY', w=['MDRH'], comment='entry = RAM frame, present, writeable'),
        W(pt_we=True, comment='table 0 [page] <- MDR'),
        W(y='IMM', imm=0x38, op='PASSY', w=['MDRH'], comment='entry = I/O-space frame'),
        W(pt_we=True, force=True, comment='table 1 [page] <- MDR'),
        W(x='MDRL', op='INC', w=['MDRL']),
        W(x='MARH', y='IMM', imm=8, op='ADD', w=['MARH'], uzf='alu'),
        W(next=('b', 'ZF', t + 'pt', True, True)),
        W(y='IMM', imm=0x08, op='PASSY', w=['MSWL'], comment='paging on'),
        W(y='IMM', imm=0x00, op='PASSY', w=['MARL', 'MARH']),
        L(t + 'cp'),
        W(rd=True, force=True, mdr_data=['MDRL'], comment='copy boot ROM -> RAM 0000-7FFF'),
        W(wr='L'),
        W(x='MARL', op='INC', w=['MARL'], ucf='alu'),
        W(x='MARH', op='ADDU', w=['MARH'], usf='z7'),
        W(next=('b', 'SF', t + 'cp', True, True)),
        W(y='IMM', imm=0x00, op='PASSY', w=['PCL', 'PCH', 'MARL', 'MARH'], next='fetch',
          comment='PC = 0000h')]

def trap_words():
    """0x20: DMA request or interrupt (8080 style: RST 7)"""
    t = 'trap_'
    return [W(next=('b', 'DMA', 'dma'), w=['INTVEC'], comment='trap: DMA or interrupt'),
            W(x='MSWL', y='IMM', imm=0xFD, op='AND', w=['MSWL'], int_ack=True, comment='ack, disable interrupts')] + \
           push16('PCH', 'PCL') + [
            W(y='IMM', imm=0x38, op='PASSY', w=['PCL', 'MARL']),
            FETCH(y='IMM', imm=0, op='PASSY', w=['PCH', 'MARH'])]

# palavras de DMA (00.13-00.15) e palavra vazia, copiadas do microcodigo original do Baffa-1
DMA_WORDS = {13: '04004020f40000f08fffff47c00100',
             14: '0138c000000000f08fffff47c00000',
             15: '02004020dc0000f08fffff47c0fe00'}
BLANK_WORD = '0000c000000000f08fffff47c00000'

def build():
    img = Image()
    # fetch at 0x10/0x11
    img.place('fetch', fetch_words(), [(0x10, 0x11)])
    for a, hx in DMA_WORDS.items():
        w = bytearray.fromhex(hx); w[10] &= 0x7F                     # escape_1 = 0
        img.words[a] = bytes(w); img.owner[a] = 'dma'
    img.desc[13] = 'DMA request (from original microcode)'
    # trap at 0x20 (branch to DMA at 13)
    img.place('trap', [W(next=('b', 'DMA', -19), w=['INTVEC'], comment='trap: DMA or interrupt')] +
              trap_words()[1:], [(0x20, 0x3F)])
    # reset: 0..12, then 0x12..0x1F, then 0x40..0x4F
    img.place('reset', reset_words(), [(0x00, 0x0C), (0x12, 0x1F), (0x40, 0x4F)])
    sizes = {}
    for op in range(256):
        r = routine(op)
        if r is None: continue
        start = op * 64 + 16
        end = min(op * 64 + 79, 16383)
        _, n = img.place('op%02X' % op, r, [(start, end)])
        sizes[op] = n
    blank = bytearray.fromhex(BLANK_WORD); blank[10] &= 0x7F
    return img, sizes, blank

MNEM = {}
def mnemonics():
    cc = ['NZ', 'Z', 'NC', 'C', 'PO', 'PE', 'P', 'M']
    rp = ['B', 'D', 'H', 'SP']
    m = {}
    for op in range(256):
        h, d, s = op >> 6, (op >> 3) & 7, op & 7
        if h == 1: m[op] = 'HLT' if op == 0x76 else 'MOV %s,%s' % (RN[d], RN[s]); continue
        if h == 2: m[op] = ['ADD', 'ADC', 'SUB', 'SBB', 'ANA', 'XRA', 'ORA', 'CMP'][d] + ' ' + RN[s]; continue
        if h == 0:
            if s == 0: m[op] = 'NOP' if d == 0 else '*NOP'
            elif s == 1: m[op] = ('LXI %s,d16' if d % 2 == 0 else 'DAD %s') % rp[d >> 1]
            elif s == 2: m[op] = ['STAX B', 'LDAX B', 'STAX D', 'LDAX D', 'SHLD a16', 'LHLD a16', 'STA a16', 'LDA a16'][d]
            elif s == 3: m[op] = ('INX %s' if d % 2 == 0 else 'DCX %s') % rp[d >> 1]
            elif s == 4: m[op] = 'INR ' + RN[d]
            elif s == 5: m[op] = 'DCR ' + RN[d]
            elif s == 6: m[op] = 'MVI %s,d8' % RN[d]
            else: m[op] = ['RLC', 'RRC', 'RAL', 'RAR', 'DAA', 'CMA', 'STC', 'CMC'][d]
            continue
        if s == 0: m[op] = 'R' + cc[d]
        elif s == 1: m[op] = ['POP B', 'RET', 'POP D', '*RET', 'POP H', 'PCHL', 'POP PSW', 'SPHL'][d]
        elif s == 2: m[op] = 'J%s a16' % cc[d]
        elif s == 3: m[op] = ['JMP a16', '*JMP a16', 'OUT d8', 'IN d8', 'XTHL', 'XCHG', 'DI', 'EI'][d]
        elif s == 4: m[op] = 'C%s a16' % cc[d]
        elif s == 5: m[op] = ['PUSH B', 'CALL a16', 'PUSH D', '*CALL a16', 'PUSH H', '*CALL a16', 'PUSH PSW', '*CALL a16'][d]
        elif s == 6: m[op] = ['ADI', 'ACI', 'SUI', 'SBI', 'ANI', 'XRI', 'ORI', 'CPI'][d] + ' d8'
        else: m[op] = 'RST %d' % d
    return m

if __name__ == '__main__':
    out = sys.argv[1]
    img, sizes, blank = build()
    R = img.roms(blank)
    os.makedirs(out, exist_ok=True)
    for i in range(15):
        open(os.path.join(out, 'rom%d' % i), 'wb').write(R[i])
    m = mnemonics()
    with open(os.path.join(out, 'opcodes.txt'), 'w') as f:
        for op in range(256):
            f.write('%02X  %-12s %2s palavras\n' % (op, m[op], sizes.get(op, 0) if op else '0 (fetch)'))
    tot = len(img.words)
    print('microwords used:', tot, ' largest routine: %02X (%d)' % max(sizes.items(), key=lambda x: x[1]))
