# Baffa-1 microcode - "versao original" - patch generator
import sys, os, re
sys.path.insert(0, '/home/claude/tools')
import udec
from walk import walk, isblank, decode, succ
SRC = '/home/claude/src/baffa-1_emulator/roms/'
OUT = sys.argv[1]
R = [bytearray(open(SRC + 'rom%d' % i, 'rb').read()) for i in range(15)]
D = bytearray(open(SRC + 'rom', 'rb').read())
BLANK = [R[r][0x3fff] for r in range(15)]
ORIG = [bytes(r) for r in R]
log = []

def getw(a): return [R[r][a] for r in range(15)]
def setw(a, w): 
    for r in range(15): R[r][a] = w[r]
def getd(a): return bytes(D[a * 256:(a + 1) * 256])
def setd(a, s):
    if isinstance(s, str): s = s.encode('latin1')
    s = s[:255]; D[a * 256:(a + 1) * 256] = s + b'\0' * (256 - len(s))
def setname(op, s):
    s = s.encode('latin1'); D[0x400000 + op * 256:0x400000 + op * 256 + 256] = s + b'\0' * (256 - len(s))
def oldname(op): return bytes(D[0x400000 + op * 256:0x400000 + op * 256 + 256]).split(b'\0')[0].decode('latin1')
def nxt(w): return w[0] & 3
def off(w):
    o = (w[0] >> 2) | ((w[1] & 1) << 6)
    return o - 128 if o & 64 else o
def with_next(w, n, o=0):
    w = list(w); assert -64 <= o <= 63
    o &= 0x7f
    w[0] = (w[0] & 0x03 & 0) | n | ((o & 0x3f) << 2)
    w[1] = (w[1] & 0xfe) | (o >> 6)
    return w
def with_imm(w, v): w = list(w); w[13] = v; return w

# ---- templates (taken from existing, proven microcode) ----
TRAP = [getw(1 * 64 + 2 + i) for i in range(29)]          # setptb privilege-trap path, 01.02..01.30
TRAPD = [getd(1 * 64 + 2 + i) for i in range(29)]
assert all(nxt(w) == 0 and off(w) == 1 for w in TRAP[:-1]) and nxt(TRAP[-1]) == 2
MODE_BR = getw(1 * 64 + 0)                                 # brch on MODE (user) - 01.00
NOP_FETCH = with_next(BLANK, 2)

def put_trap(base, vec, label):
    for i, w in enumerate(TRAP):
        a = base + i
        assert isblank_now(a), 'trap overlaps %04X' % a
        setw(a, with_imm(w, vec) if i == 23 else w)
        d = TRAPD[i]
        if i == 0: d = ('*** %s trap (vector %02Xh) ***\n' % (label, vec)).encode() + d.split(b'\0')[0]
        if i == 23: d = ('marl = %02Xh (%s trap vector)\nmarh = 00' % (vec, label)).encode()
        setd(a, d)

def isblank_now(a): return getw(a) == BLANK

def insert_at16(op):
    """open a free word at op.16 by shifting words 16..62 of the slot up by one, fixing offsets"""
    base = op * 64
    assert isblank_now(base + 63)
    old = [getw(base + p) for p in range(64)]; oldd = [getd(base + p) for p in range(64)]
    m = lambda p: p + 1 if p >= 16 else p
    for p in range(64):
        w = old[p]
        if w == BLANK: continue
        n = nxt(w)
        if n in (0, 1):
            t = p + off(w)
            assert 0 <= t < 64
            if n == 1: assert p != 15
            w = with_next(w, n, m(t) - m(p))
        old[p] = w
    for p in range(16, 64): setw(base + p, BLANK); setd(base + p, b'')
    for p in range(64):
        if old[p] != BLANK or oldd[p].strip(b'\0'):
            setw(base + m(p), old[p]); setd(base + m(p), oldd[p])

# ---- 1. AE.50: division by zero uses vector 14h (TRAP_DIV_ZERO), not 16h (UNDEFINED_OPCODE)
a = 0xAE * 64 + 50; assert R[13][a] == 0x16
w = getw(a); w[13] = 0x14; setw(a, w)
setd(a, 'marl = 14h (div by zero trap, entry 1 of the exception table at 12h)')
log.append('AE.50  div by zero: vector 16h -> 14h (TRAP_DIV_ZERO)')

# ---- 2. privilege checks
def guard(op, slot, label):
    base = op * 64
    if slot == 'E':
        insert_at16(op)
        entry = base + 16
    else:  # primary at 0: requires word 0 single + shift by one: done manually (only 0D)
        raise Exception
    return entry
PT = {}
# 0D primary (stostat): word0 -> branch, word1 -> original; 0D has only words 0 and 16
for op, label in [(0x0C, 'sti'), (0x0D, 'cli'), (0x0F, 'stomsks'), (0x06, 'paging_off'), (0x09, 'paging_on'), (0x08, 'supcpy')]:
    insert_at16(op)
    put_trap(op * 64 + 32, 0x12, 'privilege')
    setw(op * 64 + 16, with_next(MODE_BR, 1, 16)); setd(op * 64 + 16, 'if mode = 1 (user) jump +16 (privilege trap)\nelse +1 and execute %s' % label)
    log.append('FD %02X  %s: MODE test added (user mode -> privilege trap 12h)' % (op, label))
op = 0x0D; base = op * 64
w0, d0 = getw(base), getd(base)
assert isblank_now(base + 1)
setw(base + 1, w0); setd(base + 1, d0)
setw(base, with_next(MODE_BR, 1, 32)); setd(base, 'if mode = 1 (user) jump +32 (privilege trap)\nelse +1 and execute stostat')
log.append('0D     stostat: MODE test added (user mode -> privilege trap 12h)')

# ---- 3. escaped entries that fell into the middle of another routine
for op in [0x01, 0x05, 0x02, 0x03, 0x04, 0x4B, 0x4C, 0xAE]:
    insert_at16(op)
    used = max(p for p in range(64) if not isblank_now(op * 64 + p))
    if used + 1 + 29 <= 64 and used < 34:
        put_trap(op * 64 + 34, 0x16, 'undefined opcode')
        setw(op * 64 + 16, with_next(BLANK, 0, 18)); setd(op * 64 + 16, 'FD %02X is not an instruction\njump +18 (undefined opcode trap)' % op)
        log.append('FD %02X  undefined: entry moved out of the primary routine -> undefined opcode trap 16h' % op)
    else:
        setw(op * 64 + 16, NOP_FETCH); setd(op * 64 + 16, 'FD %02X is not an instruction\nno room for a trap in this slot: acts as NOP\nfetch' % op)
        log.append('FD %02X  undefined: entry moved out of the primary routine -> NOP (no room for trap)' % op)

# ---- 4. missing microcode -> undefined opcode trap
und = []
for op in range(256):
    if op == 0xFD: pass
    ent = op * 64 + 16
    if op in (0x00,): continue
    if isblank_now(ent) or op == 0xC3:
        if op == 0xC3:
            for p in range(16, 25): setw(op * 64 + p, BLANK); setd(op * 64 + p, b'')
        prim = walk(op * 64)[0] if not isblank_now(op * 64) else set()
        assert all(x % 64 < 16 for x in prim), op
        put_trap(ent, 0x16, 'undefined opcode')
        und.append(op)
op = 0xB8; assert isblank_now(op * 64)
assert 0xB8 in und
setw(op * 64, with_next(BLANK, 0, 16)); setd(op * 64, 'B8 is not an instruction\njump +16 (undefined opcode trap)')
log.append('B8     mov word[u16],u16 had no microcode: now undefined opcode trap 16h (removed from TASM1.TAB)')
log.append('FD xx  %d escaped opcodes without microcode (incl. FD C3 partial): now undefined opcode trap 16h' % len(und))

# ---- names
for op in und:
    n = oldname(op)
    if ' - ' in n: setname(op, n.split(' - ')[0].rstrip() + ' - undef')
setname(0xB8, 'undef - undef')

# ---- 5. dead words -> blank
for r in range(15): udec.roms[r] = bytes(R[r])
roots = [0, 13, 16, 32] + [op * 64 for op in range(1, 256)] + [op * 64 + 16 for op in range(1, 256)]
reach = set()
for e in roots:
    if not isblank_now(e): reach |= walk(e)[0]
dead = [a for a in range(16384) if not isblank_now(a) and a not in reach]
for a in dead: setw(a, BLANK)
log.append('%d unreachable leftover words cleared (blank)' % len(dead))

os.makedirs(OUT, exist_ok=True)
for i in range(15): open(os.path.join(OUT, 'rom%d' % i), 'wb').write(R[i])
open(os.path.join(OUT, 'rom'), 'wb').write(D)
open(os.path.join(OUT, 'patch.log'), 'w').write('\n'.join(log) + '\n')
print('\n'.join(log)); print('undefined escaped:', ' '.join('%02X' % o for o in und))
