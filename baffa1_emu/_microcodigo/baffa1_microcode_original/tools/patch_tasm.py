import sys,re
src,dst=sys.argv[1],sys.argv[2]
L=open(src,encoding='latin1').read().split('\n')
def key(ln): return re.sub(r'\s+',' ',ln.strip())
def find(prefix):
    idx=[i for i,l in enumerate(L) if key(l).startswith(prefix)]
    assert len(idx)==1,(prefix,idx); return idx[0]
def mk(m,args,hx,sz):
    t=(m+' '+args) if args else m+' ""'
    return t+'\t'*max(1,(6-len(t)//4))+hx+'\t'+str(sz)+'\t\tNOP\t\t\t1'
log=[]
# fixes
i=find('MOV B,[BP+D] 2D'); del L[i]; log.append('removed  MOV B,[BP+D] (2D is mov b,d; no such instruction)')
i=find('MOV WORD[@],@ B8'); del L[i]; log.append('removed  MOV WORD[@],@ (B8 has no microcode)')
i=find('MOV G,DI 7DFD'); L[i]=L[i].replace('7DFD','7EFD'); log.append('fixed    MOV G,DI  FD 7D (dec b) -> FD 7E')
i=find('LEA D,[BP+A*2^+@+B] F9FD'); L[i]=L[i].replace('F9FD','F8FD'); log.append('fixed    LEA D,[BP+A*2^+@+B]  FD F9 -> FD F8')
# additions: (insert before line starting with, entries)
ADD=[('MOV [@],AL 3D',[('MOV','[D],BL','3EFD',2),('MOV','[D+@],BL','3FFD',4),('MOV','[SP+@],AL','40FD',4),('MOV','[SP+D],AL','41FD',2),('MOV','[SP+@],A','45FD',4),('MOV','[SP+D],A','46FD',2)]),
 ('SUB A,@ 5F',[('SUB','A,C','5DFD',2),('SUB','A,D','5EFD',2)]),
 ('SUB B,@ 61',[('SUB','B,A','5FFD',2),('SUB','B,C','60FD',2),('SUB','B,D','61FD',2)]),
 ('SUB C,@ 62',[('SUB','C,A','62FD',2),('SUB','C,B','63FD',2),('SUB','C,D','64FD',2)]),
 ('SUB D,@ 63',[('SUB','D,C','65FD',2)]),
 ('ADD AL,@ 6A',[('ADD','AL,AH','66FD',2),('ADD','AL,BH','67FD',2),('ADD','AL,CL','68FD',2),('ADD','AL,CH','69FD',2),('ADD','AL,DL','6AFD',2),('ADD','AL,DH','6BFD',2)]),
 ('ADD BL,@ 6C',[('ADD','BL,AH','6DFD',2)]),
 ('ADD CL,@ 6D',[('ADD','CL,AL','6EFD',2),('ADD','CL,AH','6FFD',2)]),
 ('CMP BYTE[@],@ BC',[('CMP','BYTE[SP+@],@','BFFD',5)]),
 ('CMP WORD[@],@ B3',[('CMP','WORD[SP+@],@','B6FD',6)]),
 ('SUPSTART "" 09FD',[('SUPSTOP','','06FD',2)]),
]
for before,ents in ADD:
    i=find(before)
    for m,a,h,s in reversed(ents):
        L.insert(i,mk(m,a,h,s)); 
    for m,a,h,s in ents: log.append('added    %-22s FD %s'%(m+' '+a,h[:2]))
open(dst,'w',encoding='latin1',newline='\n').write('\n'.join(L))
print('\n'.join(log))
