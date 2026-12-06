import sys
R='/home/claude/src/baffa-1_emulator/roms/'
roms=[open(R+'rom%d'%i,'rb').read() for i in range(15)]
desc=open(R+'rom','rb').read()
def b(r,a,bit,n=1): return (roms[r][a]>>bit)&((1<<n)-1)
FIELDS=[('next',0,0,2),('offs',0,2,6),('offs6',1,0,1),('cinv',1,1,1),('cfsrc',1,2,1),('csel',1,3,4),('esc0',1,7,1),
('uzf',2,0,2),('ucf',2,2,2),('usf',2,4,1),('uof',2,5,1),('ir_wrt',2,6,1),('st_wrt',2,7,1),
('shift',3,0,3),('zout',3,3,2),('asrc',3,5,3),('asrc_h',4,0,3),('aop',4,3,4),('amode',4,7,1),
('acfin',5,0,2),('acfinv',5,2,1),('zfin',5,3,2),('acfoinv',5,5,1),('cfin',5,6,2),('cfin2',6,0,1),
('sfin',6,1,2),('ofin',6,3,3),('rd',6,6,1),('wr',6,7,1),('bsrc',7,0,3),('disp',7,3,1)]
WR=[(7,4,'dl'),(7,5,'dh'),(7,6,'cl'),(7,7,'ch'),(8,0,'bl'),(8,1,'bh'),(8,2,'al'),(8,3,'ah'),(8,7,'mdrl'),(9,0,'mdrh'),(9,1,'tdrl'),(9,2,'tdrh'),(9,3,'dil'),(9,4,'dih'),(9,5,'sil'),(9,6,'sih'),(9,7,'marl'),(10,0,'marh'),(10,1,'bpl'),(10,2,'bph'),(10,3,'pcl'),(10,4,'pch'),(10,5,'spl'),(10,6,'sph'),(11,1,'intvec'),(11,2,'mask'),(11,6,'ptb'),(11,7,'pagtbl_we'),(12,6,'gl'),(12,7,'gh'),(2,6,'IR'),(2,7,'MSW')]
def word(a): return [roms[r][a] for r in range(15)]
def decode(a):
    f={n:b(r,a,bit,w) for n,r,bit,w in FIELDS}
    off=f['offs']|(f['offs6']<<6)
    if off&64: off-=128
    f['offset']=off
    f['writes']=[n for r,bit,n in WR if b(r,a,bit)==0]
    f['esc1']=b(10,a,7); f['esc_in']=b(11,a,0)
    f['mdr_in']=b(8,a,4); f['mdr_out']=b(8,a,5); f['mdr_oe']=b(8,a,6)
    f['mar_in']=b(11,a,3); f['int_ack']=b(11,a,4); f['clr_ints']=b(11,a,5)
    f['mdr2pt']=b(12,a,0); f['fuser']=b(12,a,1); f['imm']=roms[13][a]
    f['spare12']=b(12,a,2,4); f['r14']=roms[14][a]
    return f
def dtext(op,c):
    s=desc[(256*64*op)+256*c:(256*64*op)+256*c+256].split(b'\0')[0]
    return s.decode('latin1')
def opname(op): return desc[0x400000+op*256:0x400000+op*256+256].split(b'\0')[0].decode('latin1')
NX={0:'offs',1:'brch',2:'FETCH',3:'IR'}
def fmt(a):
    f=decode(a)
    s='%-5s'%NX[f['next']]
    if f['next']in(0,1): s+=' %+d'%f['offset']
    if f['next']==1: s+=' c%d%s%s'%(f['csel'],'!' if f['cinv'] else '','/u' if f['cfsrc'] else '')
    s+=' W:'+','.join(f['writes'])
    if f['rd']==0: s+=' RD'
    if f['wr']==0: s+=' WR'
    return s
CN=['ZF','CF','SF','OF','SF!=OF','ZF|SF!=OF','ZF|CF','DMA','MODE','WAIT','INTPEND','EXTIN','DIR','DISPREG','0(14)','0(15)']
def dump(op,maxlen=70):
  print('== %02X %s'%(op,opname(op)))
  for c in range(64):
    a=op*64+c
    t=dtext(op,c)
    blank=all(roms[r][a]==roms[r][0x3fff] for r in range(15))
    if not blank or t:
      f=decode(a)
      ex=''
      if f['next']==1: ex=' ['+CN[f['csel']]+(' inv' if f['cinv'] else '')+']'
      if f['esc0']: ex+=' ESC0'
      print('%02X.%02d %s%s | %s'%(op,c,fmt(a),ex,t.replace('\n',' / ')[:maxlen]))
