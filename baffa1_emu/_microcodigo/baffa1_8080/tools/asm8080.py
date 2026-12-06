#!/usr/bin/env python3
# Small two-pass Intel 8080 assembler.
# Accepts the DRI / Macro Assembler AS syntax used by the CP/M 2.2 sources:
#   labels (with or without ':'), equ, set, org, db, dw, ds, end,
#   if / ifdef / ifndef / else / endif, title/page/.cpu (ignored),
#   numbers 12, 0ffh, 1010b, 17o/17q, 'c', "c", $ ; operators + - * / % & | ^ ~ << >>
#   and the words shl shr and or xor not mod high low.
# usage: asm8080.py src.asm out.bin [-D name=value ...] [-l listing] [--range start-end]
import re, sys

REG = {'B': 0, 'C': 1, 'D': 2, 'E': 3, 'H': 4, 'L': 5, 'M': 6, 'A': 7}
RP = {'B': 0, 'D': 1, 'H': 2, 'SP': 3}
RPP = {'B': 0, 'D': 1, 'H': 2, 'PSW': 3}
CC = ['NZ', 'Z', 'NC', 'C', 'PO', 'PE', 'P', 'M']
ALU = ['ADD', 'ADC', 'SUB', 'SBB', 'ANA', 'XRA', 'ORA', 'CMP']
ALUI = ['ADI', 'ACI', 'SUI', 'SBI', 'ANI', 'XRI', 'ORI', 'CPI']
IMPL = {'NOP': 0x00, 'RLC': 0x07, 'RRC': 0x0F, 'RAL': 0x17, 'RAR': 0x1F, 'DAA': 0x27, 'CMA': 0x2F,
        'STC': 0x37, 'CMC': 0x3F, 'HLT': 0x76, 'RET': 0xC9, 'XTHL': 0xE3, 'XCHG': 0xEB, 'PCHL': 0xE9,
        'SPHL': 0xF9, 'DI': 0xF3, 'EI': 0xFB}
A16 = {'JMP': 0xC3, 'CALL': 0xCD, 'SHLD': 0x22, 'LHLD': 0x2A, 'STA': 0x32, 'LDA': 0x3A}
for i, c in enumerate(CC):
    IMPL['R' + c] = 0xC0 + 8 * i
    A16['J' + c] = 0xC2 + 8 * i
    A16['C' + c] = 0xC4 + 8 * i

class AsmError(Exception): pass

def split_args(s):
    out, cur, q = [], '', None
    for ch in s:
        if q:
            cur += ch
            if ch == q: q = None
        elif ch in '\'"':
            q = ch; cur += ch
        elif ch == ',':
            out.append(cur.strip()); cur = ''
        else:
            cur += ch
    if cur.strip() or out: out.append(cur.strip())
    return out

def strip_comment(line):
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q: q = None
        elif ch in '\'"':
            q = ch
        elif ch == ';':
            return line[:i]
    return line

class Asm:
    def __init__(self, defines=None):
        self.defines = dict(defines or {})
    def num(self, tok):
        t = tok.upper()
        if re.fullmatch(r'[0-9][0-9A-F]*H', t): return int(t[:-1], 16)
        if re.fullmatch(r'[01]+B', t): return int(t[:-1], 2)
        if re.fullmatch(r'[0-7]+[OQ]', t): return int(t[:-1], 8)
        if re.fullmatch(r'[0-9]+D?', t): return int(t.rstrip('D'))
        return None
    def ev(self, expr):
        expr = expr.strip()
        toks = re.findall(r"'(?:[^']|'')*'|\"[^\"]*\"|\$[0-9A-Fa-f]+|[A-Za-z_?@.][\w?@.$]*|\d\w*|<<|>>|[-+*/%&|^~()$<>]", expr)
        py = []
        for tk in toks:
            if tk[0] in '\'"':
                s = tk[1:-1].replace("''", "'")
                if len(s) == 1: py.append(str(ord(s)))
                elif len(s) == 2: py.append(str(ord(s[0]) << 8 | ord(s[1])))
                else: raise AsmError('string in expression: ' + tk)
                continue
            if tk == '$': py.append(str(self.pc)); continue
            if tk[0] == '$' and len(tk) > 1: py.append(str(int(tk[1:], 16))); continue
            if tk[0].isdigit():
                v = self.num(tk)
                if v is None: raise AsmError('bad number ' + tk)
                py.append(str(v)); continue
            u = tk.upper()
            ops = {'SHL': '<<', 'SHR': '>>', 'AND': '&', 'OR': '|', 'XOR': '^', 'NOT': '~', 'MOD': '%'}
            if u in ops: py.append(ops[u]); continue
            if u in ('HIGH', 'LOW'): py.append('_' + u.lower()); continue
            if tk[0] in '<>' or tk in '-+*/%&|^~()': py.append(tk.replace('/', '//')); continue
            if u in self.sym: py.append(str(self.sym[u])); continue
            if self.pass_ == 1: py.append('0'); self.undef = True; continue
            raise AsmError('undefined symbol ' + tk)
        try:
            v = eval(' '.join(py), {'__builtins__': {}}, {'_high': lambda x: (x >> 8) & 255, '_low': lambda x: x & 255})
        except Exception as e:
            raise AsmError('bad expression "%s": %s' % (expr, e))
        return int(v)
    def emit(self, *bs):
        for b in bs:
            self.out[self.pc & 0xFFFF] = b & 0xFF
            self.pc += 1
    def run(self, text):
        self.sym = {k.upper(): v for k, v in self.defines.items()}
        for self.pass_ in (1, 2):
            self.pc = 0; self.out = {}; self.cond = []; self.listing = []
            if self.pass_ == 2: self.sym = {**{k.upper(): v for k, v in self.defines.items()}, **self.sym2}
            self.sym2 = dict(self.sym) if self.pass_ == 1 else self.sym2
            for ln, raw in enumerate(text.split('\n'), 1):
                try:
                    if self.line(raw) == 'end': break
                except AsmError as e:
                    raise AsmError('line %d: %s\n  %s' % (ln, e, raw.rstrip()))
            if self.pass_ == 1:
                self.sym2 = dict(self.sym)
        return self.out
    def active(self):
        return all(self.cond)
    def define(self, name, val, redefine=False):
        u = name.upper()
        self.sym[u] = val & 0xFFFF if val >= 0 else val & 0xFFFF
    def line(self, raw):
        s = strip_comment(raw).rstrip()
        if not s.strip(): return
        label = None
        m = re.match(r'^([A-Za-z_?@.][\w?@.$]*):\s*(.*)$', s.strip()) if not s[0].isspace() or ':' in s.split()[0] else None
        if m and not m.group(1).upper() in ('IF',):
            label, rest = m.group(1), m.group(2)
        else:
            rest = s.strip()
            if not s[0].isspace():
                parts = rest.split(None, 1)
                if len(parts) > 1 and parts[1].split(None, 1)[0].upper() in ('EQU', 'SET', '='):
                    label, rest = parts[0], parts[1]
                elif parts[0].upper() not in DIRECTIVES and parts[0].upper() not in ALLMN:
                    label = parts[0]; rest = parts[1] if len(parts) > 1 else ''
        parts = rest.split(None, 1)
        op = parts[0].upper() if parts else ''
        arg = parts[1].strip() if len(parts) > 1 else ''
        # conditionals are always processed
        if op in ('IF', 'IFDEF', 'IFNDEF'):
            if not self.active(): self.cond.append(False); return
            if op == 'IF': v = self.ev(arg) != 0
            elif op == 'IFDEF': v = arg.upper() in self.defines_upper()
            else: v = arg.upper() not in self.defines_upper()
            self.cond.append(v); return
        if op == 'ELSE':
            outer = all(self.cond[:-1]); self.cond[-1] = outer and not self.cond[-1]
            if not outer: self.cond[-1] = False
            return
        if op == 'ENDIF':
            self.cond.pop(); return
        if not self.active(): return
        if op in ('EQU', '='):
            self.define(label, self.ev(arg)); return
        if op == 'SET':
            self.define(label, self.ev(arg), True); return
        if label:
            if self.pass_ == 1 and label.upper() in self.sym and label.upper() not in self.defines_upper():
                raise AsmError('duplicate label ' + label)
            self.define(label, self.pc)
        if not op: return
        start = self.pc
        r = self.instr(op, arg)
        if self.pass_ == 2:
            self.listing.append((start, [self.out.get(a & 0xFFFF, 0) for a in range(start, self.pc)][:8], raw.rstrip()))
        return r
    def defines_upper(self):
        return {k.upper() for k in self.defines}
    def reg(self, a):
        u = a.strip().upper()
        if u not in REG: raise AsmError('bad register ' + a)
        return REG[u]
    def instr(self, op, arg):
        a = split_args(arg) if arg else []
        if op == 'ORG': self.pc = self.ev(arg); return
        if op == 'END': return 'end'
        if op in ('TITLE', 'PAGE', '.CPU', 'NAME', 'EJECT', 'LIST', 'NOLIST', 'MACLIB', 'CPU'): return
        if op == 'DB':
            for x in a:
                if x[0] in '\'"' and x[-1] == x[0] and len(x) > 3:
                    for ch in x[1:-1].replace("''", "'") if x[0] == "'" else x[1:-1]: self.emit(ord(ch))
                else:
                    self.emit(self.ev(x))
            return
        if op == 'DW':
            for x in a:
                v = self.ev(x); self.emit(v & 255, (v >> 8) & 255)
            return
        if op == 'DS':
            self.pc += self.ev(a[0]); return
        if op in IMPL: self.emit(IMPL[op]); return
        if op in A16: v = self.ev(a[0]); self.emit(A16[op], v, v >> 8); return
        if op == 'MOV': self.emit(0x40 | self.reg(a[0]) << 3 | self.reg(a[1])); return
        if op == 'MVI': self.emit(0x06 | self.reg(a[0]) << 3, self.ev(a[1])); return
        if op in ('INR', 'DCR'): self.emit((0x04 if op == 'INR' else 0x05) | self.reg(a[0]) << 3); return
        if op in ALU: self.emit(0x80 | ALU.index(op) << 3 | self.reg(a[0])); return
        if op in ALUI: self.emit(0xC6 | ALUI.index(op) << 3, self.ev(a[0])); return
        if op in ('LXI', 'DAD', 'INX', 'DCX'):
            rp = RP[a[0].upper()]
            if op == 'LXI': v = self.ev(a[1]); self.emit(0x01 | rp << 4, v, v >> 8)
            else: self.emit({'DAD': 0x09, 'INX': 0x03, 'DCX': 0x0B}[op] | rp << 4)
            return
        if op in ('PUSH', 'POP'):
            self.emit((0xC5 if op == 'PUSH' else 0xC1) | RPP[a[0].upper()] << 4); return
        if op in ('STAX', 'LDAX'):
            rp = {'B': 0, 'D': 1}[a[0].upper()]
            self.emit((0x02 if op == 'STAX' else 0x0A) | rp << 4); return
        if op in ('IN', 'OUT'): self.emit(0xDB if op == 'IN' else 0xD3, self.ev(a[0])); return
        if op == 'RST': self.emit(0xC7 | (self.ev(a[0]) & 7) << 3); return
        raise AsmError('unknown mnemonic ' + op)

DIRECTIVES = {'ORG', 'EQU', 'SET', 'DB', 'DW', 'DS', 'END', 'IF', 'IFDEF', 'IFNDEF', 'ELSE', 'ENDIF',
              'TITLE', 'PAGE', '.CPU', 'NAME', 'EJECT', 'LIST', 'NOLIST', 'MACLIB', 'CPU', '='}
ALLMN = set(IMPL) | set(A16) | set(ALU) | set(ALUI) | {'MOV', 'MVI', 'INR', 'DCR', 'LXI', 'DAD', 'INX', 'DCX',
                                                       'PUSH', 'POP', 'STAX', 'LDAX', 'IN', 'OUT', 'RST'}

def assemble(path, defines=None):
    a = Asm(defines)
    out = a.run(open(path, encoding='latin1').read())
    return a, out

def main():
    args = sys.argv[1:]
    src, dst = args[0], args[1]
    defs = {}; lst = None; rng = None
    i = 2
    while i < len(args):
        if args[i] == '-D':
            k, _, v = args[i + 1].partition('=')
            defs[k] = Asm().num(v) if v else 1; i += 2
        elif args[i] == '-l': lst = args[i + 1]; i += 2
        elif args[i] == '--range':
            s, e = args[i + 1].split('-'); rng = (int(s, 16), int(e, 16)); i += 2
        else: raise SystemExit('bad arg ' + args[i])
    a, out = assemble(src, defs)
    if not out: raise SystemExit('nothing assembled')
    lo, hi = rng if rng else (min(out), max(out))
    data = bytes(out.get(x, 0) for x in range(lo, hi + 1))
    open(dst, 'wb').write(data)
    if lst:
        with open(lst, 'w') as f:
            for addr, bs, raw in a.listing:
                f.write('%04X  %-24s %s\n' % (addr, ' '.join('%02X' % b for b in bs), raw))
            f.write('\nSymbols:\n')
            for k in sorted(a.sym): f.write('%-16s %04X\n' % (k, a.sym[k] & 0xFFFF))
    print('%s: %04X-%04X (%d bytes)' % (dst, lo, hi, len(data)))
    return a

if __name__ == '__main__':
    main()
