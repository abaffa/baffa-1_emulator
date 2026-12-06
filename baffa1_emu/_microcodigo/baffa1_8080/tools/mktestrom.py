# monta a ROM de teste com um .COM em 0100h
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from asm8080 import assemble
a, out = assemble(sys.argv[1])
img = bytearray(32768)
for k, v in out.items(): img[k] = v
com = open(sys.argv[2], 'rb').read()
assert 0x100 + len(com) < 0x7E00
img[0x100:0x100 + len(com)] = com
open(sys.argv[3], 'wb').write(img)
