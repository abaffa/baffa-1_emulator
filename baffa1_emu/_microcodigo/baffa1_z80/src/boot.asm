;************************************************************************
;  ROM de boot do Baffa-1 com microcodigo Z80 - carrega o RomWBW
;
;  O reset do microcodigo mapeia os bancos 60-63 (RAM) nas quatro janelas
;  de 16K da MMU Z2, copia esta EPROM para 0000h-7FFFh e executa em 0000h.
;  Este programa le a imagem de 512K do RomWBW do disco IDE (LBA 1024 a
;  2047, dentro da area reservada de 1 MB do formato hd1k) para os bancos
;  0-31 ("ROM") usando a janela 8000h-BFFFh, e passa o controle ao RomWBW
;  com o banco 0 em 0000h, como depois de um reset numa placa com MMU Z2.
;
;  Escrito com mnemonicos 8080 (montador tools/asm8080.py).
;  Augusto Baffa - GPL v2 ou posterior
;************************************************************************

romlba	equ	1024			; primeiro setor da imagem do RomWBW
nbanks	equ	32			; 32 x 16K = 512K
win2	equ	8000h

uartd	equ	80h
uartier	equ	81h
uartfcr	equ	82h
uartlcr	equ	83h
uartlsr	equ	85h

idedat	equ	10h
idecnt	equ	12h
idelba0	equ	13h
idelba1	equ	14h
idelba2	equ	15h
idelba3	equ	16h
idecmd	equ	17h

mpg0	equ	78h			; registradores da MMU Z2
mpg2	equ	7Ah

	org	0
	di
	lxi	sp,7f00h
	mvi	a,80h			; UART 9600 8N1
	out	uartlcr
	mvi	a,12
	out	uartd
	xra	a
	out	uartier
	mvi	a,03h
	out	uartlcr
	xra	a
	out	uartier
	mvi	a,07h
	out	uartfcr
	lxi	h,banner
	call	puts

	call	ready
	lxi	d,romlba		; DE = LBA
	mvi	c,0			; C = banco
bank:	mov	a,c
	out	mpg2			; janela 2 (8000h) <- banco C
	lxi	h,win2
	mvi	b,32			; 32 setores por banco
sec:	push	b
	call	rdsec
	pop	b
	jnz	derr
	inx	d
	dcr	b
	jnz	sec
	mvi	a,'.'
	call	putc
	inr	c
	mov	a,c
	cpi	nbanks
	jnz	bank

	lxi	h,okmsg
	call	puts
	; OUT (78h),A em FFFEh: troca a janela 0 pelo banco 0 e o PC passa a 0000h
	mvi	a,0d3h
	sta	0fffeh
	mvi	a,mpg0
	sta	0ffffh
	xra	a
	jmp	0fffeh

derr:	lxi	h,dmsg
	call	puts
	hlt

; le o setor LBA DE em (HL), HL += 512; Z = ok
rdsec:	call	ready
	mvi	a,1
	out	idecnt
	mov	a,e
	out	idelba0
	mov	a,d
	out	idelba1
	xra	a
	out	idelba2
	mvi	a,0e0h
	out	idelba3
	mvi	a,20h
	out	idecmd
rs1:	in	idecmd
	mov	b,a
	ani	80h
	jnz	rs1
	mov	a,b
	ani	01h
	rnz
	mov	a,b
	ani	08h
	jz	rs1
	mvi	b,0
	push	b
	mvi	c,idedat
	db	0edh,0b2h		; INIR (256 bytes)
	db	0edh,0b2h		; INIR (256 bytes)
	pop	b
	xra	a
	ret

ready:	in	idecmd
	ani	80h
	jnz	ready
	ret

puts:	mov	a,m
	ora	a
	rz
	call	putc
	inx	h
	jmp	puts

putc:	push	psw
pc1:	in	uartlsr
	ani	20h
	jz	pc1
	pop	psw
	out	uartd
	ret

banner:	db	13,10,'Baffa-1 - microcodigo Z80 v1.0',13,10
	db	'Carregando o RomWBW do disco IDE ',0
okmsg:	db	' ok',13,10,0
dmsg:	db	13,10,'Erro ao ler o disco IDE',13,10,0

	end
