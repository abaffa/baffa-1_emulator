// Baffa-1 schematic-faithful emulator - terminal do host (teclado sem bloqueio)
// Copyright (C) 2026 Augusto Baffa - GPL v2 or later
#include "console.h"
#include <cstdio>

#if defined(_WIN32)
#include <conio.h>
#include <windows.h>
namespace console {
void raw_on() {
    HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
    DWORD mode = 0;
    if (GetConsoleMode(h, &mode)) SetConsoleMode(h, mode | 0x0004 /*ENABLE_VIRTUAL_TERMINAL_PROCESSING*/);
}
void raw_off() {}
int poll_key() { return _kbhit() ? _getch() : -1; }
bool is_tty() { return true; }
}
#else
#include <termios.h>
#include <unistd.h>
#include <fcntl.h>
namespace console {
static struct termios saved;
static bool active = false;
bool is_tty() { return isatty(0); }
void raw_on() {
    if (!isatty(0) || active) return;
    tcgetattr(0, &saved);
    struct termios t = saved;
    t.c_lflag &= ~(ICANON | ECHO | ISIG);
    t.c_iflag &= ~(ICRNL | IXON);
    t.c_cc[VMIN] = 0;
    t.c_cc[VTIME] = 0;
    tcsetattr(0, TCSANOW, &t);
    active = true;
}
void raw_off() {
    if (active) tcsetattr(0, TCSANOW, &saved);
    active = false;
}
int poll_key() {
    unsigned char c;
    int flags = fcntl(0, F_GETFL);
    fcntl(0, F_SETFL, flags | O_NONBLOCK);
    ssize_t k = read(0, &c, 1);
    fcntl(0, F_SETFL, flags);
    return k == 1 ? c : -1;
}
}
#endif
