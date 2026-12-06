// Baffa-1 schematic-faithful emulator - terminal do host
#pragma once
namespace console {
void raw_on();
void raw_off();
int poll_key();   // -1 se nenhuma tecla
bool is_tty();
}
