# tiny assembler for test programs, driven by TASM1.TAB (first match wins, like TASM)
import re,sys
def load_tab(fn):
    ents=[]
    for ln in open(fn,encoding='latin1'):
        if not ln.strip() or ln.startswith('"') or ln.startswith('.'): continue
        m=re.match(r'^(\S+)\s+(.*?)\s+([0-9A-Fa-f]{2,4})\s+(\d+)\s',ln.replace('\t',' ')+' ')
        mn,args,hx,sz=m.groups(); args=args.strip('"').replace(' ','').upper(); hx=hx.upper()
        ob=[int(hx[2:],16),int(hx[:2],16)] if len(hx)==4 else [int(hx,16)]
        rx=re.compile('^'+re.escape(mn.upper())+(re.escape(args).replace('@','(.+?)') if args else '')+'$')
        ents.append((rx,ob,int(sz)))
    return ents
def val(s,labels):
    s=s.strip()
    if s.startswith('$'): return int(s[1:],16)
    if s.startswith('%'): return int(s[1:],2)
    if s.startswith("'"): return ord(s[1])
    if re.match(r'^\d+$',s): return int(s)
    return labels[s.upper()]
def assemble(src,tab):
    ents=load_tab(tab)
    for pas in (0,1):
        labels=globals().get('_labels',{}) if pas else {}
        pc=0; out={}
        for ln in src.split('\n'):
            ln=ln.split(';')[0].rstrip()
            m=re.match(r'^(\w+):\s*(.*)$',ln.strip())
            if m: labels[m.group(1).upper()]=pc; ln=m.group(2)
            st=ln.strip()
            if not st: continue
            if st.startswith('.org'): pc=val(st.split()[1],labels); continue
            if st.startswith('.dw'):
                for x in st[3:].split(','):
                    v=val(x,labels) if pas else 0; out[pc]=v&255; out[pc+1]=v>>8; pc+=2
                continue
            if st.startswith('.db'):
                for x in st[3:].split(','):
                    out[pc]=(val(x,labels) if pas else 0)&255; pc+=1
                continue
            parts=st.split(None,1); key=parts[0].upper()+(parts[1].replace(' ','').upper() if len(parts)>1 else '')
            for rx,ob,sz in ents:
                mm=rx.match(key)
                if mm: break
            else: raise SystemExit('no match: '+st)
            bs=list(ob); n=sz-len(ob)
            ops=[o for o in mm.groups()]
            if n:
                assert len(ops)==1,(st,ops)
                # case-preserving operand from original text
                v=val(re.sub(r"(?i)'(.)'",lambda x:"'"+x.group(1)+"'",ops[0]) if pas else '0',labels) if pas else 0
                if pas and ops[0].startswith("'"):
                    v=ord(parts[1].split("'")[1])
                bs+=[v&255] if n==1 else [v&255,(v>>8)&255]
            for b in bs: out[pc]=b; pc+=1
        globals()['_labels']=labels
    img=bytearray(max(out)+1)
    for a,b in out.items(): img[a]=b
    return img,labels
if __name__=='__main__':
    img,l=assemble(open(sys.argv[1]).read(),sys.argv[2]); open(sys.argv[3],'wb').write(img)
    print(len(img),'bytes')
