# gera variantes do zexdoc.com com um subconjunto da tabela de testes (0x13A)
import sys
src, out, idx = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')]
d = bytearray(open(src, 'rb').read())
T = 0x13A - 0x100
ws = [d[T + 2*i] | d[T + 2*i + 1] << 8 for i in range(67)]
sel = [ws[i] for i in idx] + [0]
for i, v in enumerate(sel):
    d[T + 2*i] = v & 255; d[T + 2*i + 1] = v >> 8
open(out, 'wb').write(d)
