#!/usr/bin/env python3
# Roda o baffa1emu num pseudo-terminal e segue um roteiro: espera um texto, digita outro.
# uso: roteiro.py --timeout 600 -- EMU ARGS... -- "esperar=>digitar" ...
#      "\r" e "\n" sao aceitos em digitar; um passo "esperar=>" so espera.
import os, pty, sys, time, select

def main():
    a = sys.argv[1:]
    timeout = 600
    if a[0] == '--timeout': timeout = float(a[1]); a = a[2:]
    assert a[0] == '--'
    i = a.index('--', 1)
    cmd, steps = a[1:i], a[i + 1:]
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(cmd[0], cmd)
    out = b''; pos = 0; t0 = time.time()
    plan = []
    for s in steps:
        w, _, t = s.partition('=>')
        plan.append((w.encode(), t.replace('\\r', '\r').replace('\\n', '\n').encode()))
    step = 0
    while True:
        if time.time() - t0 > timeout:
            sys.stdout.write('\n[roteiro] tempo esgotado no passo %d\n' % step); break
        r, _, _ = select.select([fd], [], [], 0.2)
        if r:
            try: d = os.read(fd, 4096)
            except OSError: break
            if not d: break
            out += d
            sys.stdout.write(d.decode('latin1')); sys.stdout.flush()
        if step < len(plan):
            w, t = plan[step]
            k = out.find(w, pos)
            if k >= 0:
                pos = k + len(w)
                time.sleep(0.3)
                for ch in t:
                    os.write(fd, bytes([ch])); time.sleep(0.03)
                step += 1
        else:
            time.sleep(1.0)
            os.write(fd, b'\x1d'); time.sleep(0.5)
            break
    try: os.waitpid(pid, 0)
    except ChildProcessError: pass

if __name__ == '__main__':
    main()
