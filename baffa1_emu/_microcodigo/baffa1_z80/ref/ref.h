#ifndef REF_H
#define REF_H
#include "z80emu.h"
typedef struct REF { Z80_STATE state; unsigned char memory[1 << 16]; int is_done; } REF;
int ref_in(REF *r, int port);
void ref_out(REF *r, int port, int x);
#endif
