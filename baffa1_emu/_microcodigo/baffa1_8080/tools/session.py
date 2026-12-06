#!/usr/bin/env python3
# Roda o baffa1emu num pseudo-terminal e digita comandos no CP/M,
# esperando o prompt antes de cada um (como um usuario).
# uso: session.py EMU ROMS BIOS DISK "CMD1" "CMD2" ... [--timeout s] [--prompt 'A>']
import os, pty, sys, time, select

def main():
    args = sys.argv[1:]
    timeout = 600; prompt = b'A>'
    if '--timeout' in args:
        i = args.index('--timeout'); timeout = float(args[i + 1]); del args[i:i + 2]
    if '--prompt' in args:
        i = args.index('--prompt'); prompt = args[i + 1].encode(); del args[i:i + 2]
    emu, roms, bios, disk = args[:4]
    cmds = args[4:]
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(emu, [emu, '--roms', roms, '--bios', bios, '--disk', disk, '--save-disk'])
    out = b''; seen = 0; t0 = time.time(); ci = 0
    while True:
        if time.time() - t0 > timeout:
            sys.stdout.write('\n[session] tempo esgotado\n'); break
        r, _, _ = select.select([fd], [], [], 0.2)
        if r:
            try:
                d = os.read(fd, 4096)
            except OSError:
                break
            if not d: break
            out += d
            sys.stdout.write(d.decode('latin1')); sys.stdout.flush()
        n = out.count(prompt)
        if n > seen:
            seen = n
            time.sleep(0.3)
            if ci < len(cmds):
                for ch in cmds[ci] + '\r':
                    os.write(fd, ch.encode('latin1')); time.sleep(0.02)
                ci += 1
            else:
                os.write(fd, b'\x1d')          # Ctrl-] sai
                time.sleep(0.5)
                break
    try:
        os.waitpid(pid, 0)
    except ChildProcessError:
        pass
    return out

if __name__ == '__main__':
    main()
