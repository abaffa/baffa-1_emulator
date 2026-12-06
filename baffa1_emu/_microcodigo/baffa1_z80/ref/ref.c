/* referencia: roda uma imagem de 32 KB em 0000h (como o reset do microcodigo Baffa-1).
   porta 85h = LSR (sempre 20h), porta 80h = dado da UART; HALT encerra. */
#include <stdio.h>
#include <stdlib.h>
#include "ref.h"
int ref_in(REF *r, int port) { (void)r; return (port & 0xff) == 0x85 ? 0x20 : 0xff; }
void ref_out(REF *r, int port, int x) { if ((port & 0xff) == 0x80) { putchar(x & 0xff); static int st = 0; const char *k = "WBOOT"; if ((x & 0xff) == '#') r->is_done = 1; if ((x & 0xff) == k[st]) { if (++st == 5) r->is_done = 1; } else st = ((x & 0xff) == 'W'); } }
static REF ctx;
int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "rb");
    size_t n = fread(ctx.memory, 1, 32768, f); fclose(f); (void)n;
    Z80Reset(&ctx.state); ctx.state.pc = 0;
    long long total = 0, limit = argc > 2 ? atoll(argv[2]) : 2000000000LL;
    while (total < limit && !ctx.is_done)
        total += Z80Emulate(&ctx.state, 2000, &ctx);
    fprintf(stderr, "[ref] %lld ciclos\n", total);
    return 0;
}
