import sys; sys.path.insert(0,'/home/claude/tools')
import udec, importlib
SRC='/home/claude/src/baffa-1_emulator/roms/'; NEW=sys.argv[1]
old=[open(SRC+'rom%d'%i,'rb').read() for i in range(15)]
new=[open(NEW+'/rom%d'%i,'rb').read() for i in range(15)]
def W(rr,a): return [rr[r][a] for r in range(15)]
BL=W(old,0x3fff)
def nx(w): return w[0]&3
def of(w):
    o=(w[0]>>2)|((w[1]&1)<<6); return o-128 if o&64 else o
def succ(rr,a):
    w=W(rr,a); n=nx(w)
    if n>=2: return []
    if n==0: return [a+of(w)]
    return [a+1,a+of(w)]
def body(w): return w[2:]+[w[1]&0xfe]
def iso(oe,ne):
    m={}; st=[(oe,ne)]
    while st:
        o,n=st.pop()
        if o in m:
            if m[o]!=n: return 'conflict %04X'%o
            continue
        m[o]=n
        wo,wn=W(old,o),W(new,n)
        if body(wo)!=body(wn) or nx(wo)!=nx(wn): return 'word differs old %02X.%02d new %02X.%02d'%(o//64,o%64,n//64,n%64)
        so,sn=succ(old,o),succ(new,n)
        if wo==BL: return 'blank reached'
        st+=list(zip(so,sn))
    return None
mod_P={0x0D:1,0xB8:None}
mod_E={0x0C:17,0x0D:17,0x0F:17,0x06:17,0x09:17,0x08:17}
bad=0;checked=0
for op in range(256):
    for ent in (0,16):
        o=op*64+ent
        if W(old,o)==BL: continue
        if ent==16 and op in (1,2,3,4,5,0x4B,0x4C,0xAE,0xC3): continue
        if ent==0 and op in mod_P:
            n=op*64+mod_P[op] if mod_P[op] is not None else None
        elif ent==16 and op in mod_E: n=op*64+mod_E[op]
        else: n=o
        if n is None: continue
        if ent==0 and op in (1,2,3,4,5,0x4B,0x4C,0xAE): pass
        r=iso(o,n); checked+=1
        if r: bad+=1; print('NOT EQUIV %02X%s: %s'%(op,'E' if ent else 'P',r))
print('equivalence: checked',checked,'failures',bad)
# global checks on new
for r in range(15): udec.roms[r]=new[r]
import walk; importlib.reload(walk)
from walk import walk as wk, isblank, decode
roots=[0,13,16,32]+[op*64 for op in range(1,256)]+[op*64+16 for op in range(1,256)]
blanks=[];reach=set()
for e in roots:
    if isblank(e): blanks.append(e); continue
    s,iss,mn,mx=wk(e); reach|=s
    for i in iss:
        if i[0] in ('BLANK','CROSS','SELFLOOP'): print('ISSUE',['%04X'%x if isinstance(x,int) else x for x in i])
print('entries still blank:',['%02X.%02d'%(a//64,a%64) for a in blanks])
nonblank=[a for a in range(16384) if not isblank(a)]
print('nonblank',len(nonblank),'unreachable',len([a for a in nonblank if a not in reach]))
# P/E overlap except shared trap
ov=[]
for op in range(1,256):
    P=wk(op*64)[0]; E=wk(op*64+16)[0]
    x=P&E
    if x: ov.append(('%02X'%op,min(a%64 for a in x),max(a%64 for a in x)))
print('P/E shared words:',ov)
# privilege scan
from udec import b
def priv(a):
    f=decode(a); e=[]
    if 'MSW' in f['writes']: e.append('MSW')
    if 'ptb' in f['writes']: e.append('PTB')
    if b(11,a,7)==1: e.append('PGT')
    if 'mask' in f['writes']: e.append('MASK')
    return e
T0=[W(new,1*64+2+i) for i in range(29)]
def in_trap(a):
    # word belongs to a trap-template copy if bytes equal template word (ignoring imm)
    w=W(new,a); return any(w[:13]+w[14:]==t[:13]+t[14:] for t in T0)
for op in range(1,256):
  for ent in (0,16):
    a0=op*64+ent
    seen=set(); st=[a0]; hits=[]
    while st:
        a=st.pop()
        if a in seen or isblank(a): continue
        seen.add(a); f=decode(a)
        if f['next']==1 and f['csel']==8: continue
        p=priv(a)
        if p and not in_trap(a): hits.append('%02d:%s'%(a%64,p))
        for t in walk.succ(a):
            if t[0]=='go': st.append(t[1])
    if hits: print('unguarded %02X%s %s %s'%(op,'E' if ent else 'P',udec.opname(op),hits))
