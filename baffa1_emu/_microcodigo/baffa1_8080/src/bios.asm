;************************************************************************
;  CP/M 2.2 BIOS para o Baffa-1 com microcodigo 8080
;  Augusto Baffa - GPL v2 ou posterior
;
;  Memoria: 64 KB de RAM (tabela de paginas 0 montada pelo reset do
;           microcodigo). CCP em D400h, BDOS em DC00h, BIOS em EA00h.
;  Console: UART0 16550 (FF80h) = portas 00h-07h
;  Disco:   IDE/CF em LBA (FFD0h) = portas 50h-57h, setores de 512 bytes.
;           Registros CP/M de 128 bytes, 64 por trilha (16 setores IDE),
;           4 registros por setor, com leitura-modificacao-escrita.
;           Trilha 0 = sistema (LBA 0-10 CCP+BDOS, LBA 11-15 BIOS).
;           Disco A: = 512 trilhas = 4 MB, blocos de 2 KB, 512 entradas.
;************************************************************************

msize	equ	60			; KB de CP/M
bias	equ	(msize-20)*1024
ccp	equ	3400h+bias		; D400h
bdos	equ	ccp+806h		; DC06h
bios	equ	ccp+1600h		; EA00h

iobyte	equ	0003h
cdisk	equ	0004h
nsys	equ	11			; setores IDE com CCP+BDOS (5632 bytes)

; ---- UART 16550
uartd	equ	00h			; RBR/THR
uartier	equ	01h
uartlcr	equ	03h
uartlsr	equ	05h

; ---- IDE
idedat	equ	50h
idecnt	equ	52h
idelba0	equ	53h
idelba1	equ	54h
idelba2	equ	55h
idelba3	equ	56h
idecmd	equ	57h			; escrita: comando, leitura: status

	org	bios

	jmp	boot
wboote:	jmp	wboot
	jmp	const
	jmp	conin
	jmp	conout
	jmp	list
	jmp	punch
	jmp	reader
	jmp	home
	jmp	seldsk
	jmp	settrk
	jmp	setsec
	jmp	setdma
	jmp	read
	jmp	write
	jmp	listst
	jmp	sectran

signon:	db	13,10,'Baffa-1 (microcodigo 8080) - CP/M 2.2, ',msize/10+'0',msize mod 10+'0','K',13,10
	db	'BIOS 1.0 - disco A: IDE 4 MB',13,10,0

;------------------------------------------------------------------------
; partida a frio: vinda da ROM de boot, com o sistema ja em memoria
boot:	lxi	sp,80h
	lxi	h,signon
	call	prmsg
	xra	a
	sta	iobyte
	sta	cdisk
	jmp	gocpm

; partida a quente: recarrega CCP e BDOS da trilha 0
wboot:	lxi	sp,80h
	lxi	h,ccp
	lxi	d,0
	mvi	b,nsys
wb1:	push	b
	push	d
	call	iderd			; le LBA DE em (HL), HL += 512
	pop	d
	pop	b
	ora	a
	jnz	wberr
	inx	d
	dcr	b
	jnz	wb1

gocpm:	mvi	a,0c3h			; JMP WBOOT em 0000h
	sta	0
	lxi	h,wboote
	shld	1
	sta	5			; JMP BDOS em 0005h
	lxi	h,bdos
	shld	6
	lxi	b,80h			; DMA padrao
	call	setdma
	lda	cdisk
	mov	c,a
	jmp	ccp

wberr:	lxi	h,wbmsg
	call	prmsg
	di
	hlt
wbmsg:	db	13,10,'Erro de disco na partida a quente',13,10,0

prmsg:	mov	a,m
	ora	a
	rz
	mov	c,a
	call	conout
	inx	h
	jmp	prmsg

;------------------------------------------------------------------------
; console
const:	in	uartlsr
	ani	01h
	rz
	mvi	a,0ffh
	ret

conin:	in	uartlsr
	ani	01h
	jz	conin
	in	uartd
	ani	7fh
	ret

conout:	in	uartlsr
	ani	20h
	jz	conout
	mov	a,c
	out	uartd
	ret

list:	ret				; sem impressora
punch:	ret
listst:	mvi	a,0ffh
	ret
reader:	mvi	a,1ah
	ret

;------------------------------------------------------------------------
; disco
home:	lxi	b,0
settrk:	mov	h,b
	mov	l,c
	shld	track
	ret

setsec:	mov	a,c
	sta	sector
	ret

setdma:	mov	h,b
	mov	l,c
	shld	dmaad
	ret

sectran: mov	h,b
	mov	l,c
	ret

seldsk:	lxi	h,0
	mov	a,c
	ora	a
	rnz				; so existe o drive A:
	lxi	h,dph0
	ret

; calcula DE = LBA do registro atual e HL = hstbuf + deslocamento
calc:	lhld	track
	dad	h
	dad	h
	dad	h
	dad	h			; trilha * 16
	lda	sector
	rrc
	rrc
	ani	3fh			; setor / 4
	mov	e,a
	mvi	d,0
	dad	d
	xchg				; DE = LBA
	lda	sector
	ani	03h
	rrc				; (setor & 3) * 128 -> 00h, 80h, 100h, 180h
	mov	l,a
	ani	80h
	mov	c,a
	mov	a,l
	ani	01h
	mov	b,a
	lxi	h,hstbuf
	dad	b
	ret

read:	call	calc
	push	h
	lxi	h,hstbuf
	call	iderd
	pop	h
	ora	a
	rnz
	xchg				; DE = origem em hstbuf
	lhld	dmaad			; HL = destino
	xchg
	call	mov128			; (DE) <- (HL)... ver mov128
	xra	a
	ret

write:	call	calc
	push	h
	push	d
	lxi	h,hstbuf
	call	iderd			; le o setor inteiro
	pop	d
	pop	h
	ora	a
	rnz
	push	d
	xchg				; DE = destino em hstbuf
	lhld	dmaad			; HL = origem (DMA)
	call	mov128
	pop	d
	lxi	h,hstbuf
	call	idewr
	ret

; copia 128 bytes de (HL) para (DE)
mov128:	mvi	b,128
mv1:	mov	a,m
	stax	d
	inx	h
	inx	d
	dcr	b
	jnz	mv1
	ret

;------------------------------------------------------------------------
; IDE: le/escreve um setor de 512 bytes. DE = LBA (16 bits), HL = buffer.
; Retorna A = 0 se ok, A = 1 em erro. HL avanca 512.
iderd:	call	idesel
	mvi	a,20h
	out	idecmd
	call	idedrq
	rnz
	mvi	b,0
ir1:	in	idedat
	mov	m,a
	inx	h
	in	idedat
	mov	m,a
	inx	h
	dcr	b
	jnz	ir1
	xra	a
	ret

idewr:	call	idesel
	mvi	a,30h
	out	idecmd
	call	idedrq
	rnz
	mvi	b,0
iw1:	mov	a,m
	out	idedat
	inx	h
	mov	a,m
	out	idedat
	inx	h
	dcr	b
	jnz	iw1
	call	idebsy
	xra	a
	ret

idesel:	call	idebsy
	mvi	a,1
	out	idecnt
	mov	a,e
	out	idelba0
	mov	a,d
	out	idelba1
	xra	a
	out	idelba2
	mvi	a,0e0h			; LBA, mestre
	out	idelba3
	ret

idebsy:	in	idecmd
	ani	80h
	jnz	idebsy
	ret

idedrq:	in	idecmd
	mov	c,a
	ani	80h
	jnz	idedrq			; ainda ocupado
	mov	a,c
	ani	01h			; ERR
	jnz	ideerr
	mov	a,c
	ani	08h			; DRQ
	jz	idedrq
	xra	a
	ret
ideerr:	mvi	a,1
	ora	a
	ret

;------------------------------------------------------------------------
; tabelas do disco A:
dph0:	dw	0			; sem traducao de setores
	dw	0,0,0			; rascunho do BDOS
	dw	dirbuf
	dw	dpb0
	dw	0			; sem checksum: disco fixo
	dw	alv0

dpb0:	dw	64			; SPT  registros por trilha
	db	4			; BSH  bloco de 2 KB
	db	15			; BLM
	db	0			; EXM
	dw	2043			; DSM  (511 trilhas * 8 KB / 2 KB) - 1
	dw	511			; DRM  512 entradas de diretorio
	db	0ffh			; AL0  8 blocos de diretorio
	db	000h			; AL1
	dw	0			; CKS
	dw	1			; OFF  trilha 0 reservada ao sistema

biosend	equ	$			; fim do que vai para o disco

; ---- variaveis (nao inicializadas)
track:	ds	2
sector:	ds	1
dmaad:	ds	2
dirbuf:	ds	128
alv0:	ds	256			; (2043/8)+1
hstbuf:	ds	512

	end
