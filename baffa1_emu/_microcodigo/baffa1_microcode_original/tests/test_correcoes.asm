; vectors
.org $0000
.dw int0,int0,int0,int0,int0,int0,int0,int0
.dw reset
.dw t_priv, t_div, t_undef, int0,int0,int0,int0
.dw int0,int0,int0,int0,int0,int0,int0,int0
.org $0040
int0:    mov al, '?'
         mov [$FF80], al
         sysret
t_priv:  mov al, 'P'
         mov [$FF80], al
         sysret
t_div:   mov al, 'Z'
         mov [$FF80], al
         sysret
t_undef: mov al, 'U'
         mov [$FF80], al
         sysret
reset:   mov al, %00100000
         stostat
         mov a, $F7FF
         mov sp, a
         mov al, '['
         mov [$FF80], al
; 1. div by zero
         mov a, 7
         mov b, 0
         div a, b
         mov al, '1'
         mov [$FF80], al
; 2. undefined escaped (FD C4), FD 01 (undef), FD 02 (nop)
         .db $FD, $C4
         mov al, '2'
         mov [$FF80], al
         .db $FD, $01
         mov al, '3'
         mov [$FF80], al
         .db $FD, $02
         mov al, '4'
         mov [$FF80], al
         .db $B8
         mov al, '5'
         mov [$FF80], al
; 3. new TASM instructions
         mov a, 9
         mov c, 3
         sub a, c
         add al, '0'
         mov [$FF80], al
         mov di, $0031
         mov g, di
         mov a, g
         mov [$FF80], al
         mov al, $20
         mov ah, $13
         add al, ah
         mov [$FF80], al
         mov a, $F000
         mov sp, a
         mov al, 'k'
         mov [sp+5], al
         mov al, 0
         mov al, [sp+5]
         mov [$FF80], al
         mov al, ']'
         mov [$FF80], al
; 4. user mode
         mov a, $F7FF
         mov sp, a
         mov al, %00100100
         stostat
         mov al, 'u'
         mov [$FF80], al
         cli
         sti
         mov al, %00100000
         stostat
         lodstat
         and al, %00000100
         add al, '0'
         mov [$FF80], al
         mov al, 'E'
         mov [$FF80], al
stop:    jmp stop
