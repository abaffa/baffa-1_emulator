;************************************************************************
;  ROM de boot do Baffa-1 com microcodigo 8080
;  O reset do microcodigo liga a paginacao, copia esta ROM para a RAM
;  0000h-7FFFh e comeca a executar em 0000h.
;  Este programa inicializa a UART, le a trilha 0 do disco IDE
;  (LBA 0-15 -> D400h-F3FFh: CCP, BDOS e BIOS) e salta para a BIOS.
;  Augusto Baffa - GPL v2 ou posterior
;************************************************************************

ccp	equ	0d400h
biosad	equ	0ea00h
nload	equ	16			; setores IDE (8 KB)

uartd	equ	00h
uartdll	equ	00h
uartdlm	equ	01h
uartier	equ	01h
uartfcr	equ	02h
uartlcr	equ	03h
uartmcr	equ	04h
uartlsr	equ	05h

idedat	equ	50h
idecnt	equ	52h
idelba0	equ	53h
idelba1	equ	54h
idelba2	equ	55h
idelba3	equ	56h
idecmd	equ	57h

	org	0
	di
	lxi	sp,0d000h
	; UART0: 9600 8N1 (cristal 1,8432 MHz -> divisor 12)
	mvi	a,80h
	out	uartlcr
	mvi	a,12
	out	uartdll
	xra	a
	out	uartdlm
	mvi	a,03h
	out	uartlcr
	xra	a
	out	uartier
	mvi	a,07h
	out	uartfcr
	lxi	h,banner
	call	puts

	; reset do disco
	mvi	a,04h
	out	idecmd
	call	ready

	lxi	h,ccp
	lxi	d,0
	mvi	b,nload
ld1:	push	b
	call	rdsec
	pop	b
	jnz	derr
	inx	d
	mvi	a,'.'
	call	putc
	dcr	b
	jnz	ld1
	lxi	h,ok
	call	puts
	jmp	biosad

derr:	lxi	h,dmsg
	call	puts
	hlt

; le o setor LBA DE em (HL); Z = ok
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
	mov	c,a
	ani	80h
	jnz	rs1
	mov	a,c
	ani	01h
	rnz
	mov	a,c
	ani	08h
	jz	rs1
	mvi	b,0
rs2:	in	idedat
	mov	m,a
	inx	h
	in	idedat
	mov	m,a
	inx	h
	dcr	b
	jnz	rs2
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

banner:	db	13,10,'Baffa-1 - microcodigo 8080 v1.0',13,10
	db	'Carregando CP/M da trilha 0 do IDE ',0
ok:	db	' ok',13,10,0
dmsg:	db	13,10,'Erro ao ler o disco IDE',13,10,0

	end
