; ROM de teste: roda um programa .COM (colocado em 0100h) com um BDOS minimo
; funcao 2 (escreve E) e 9 (escreve string em DE ate '$'). JMP 0 encerra.
uart	equ	80h		; UART0 = porta 80h no microcodigo Z80
lsr	equ	85h
bdosad	equ	7E00h
	org	0
	jmp	cold
	db	0,0
	jmp	bdos
cold:	lxi	h,exit		; JMP 0 passa a ir para exit
	shld	1
	lxi	sp,bdosad
	jmp	0100h
exit:	lxi	d,msgx
	call	prstr
	di
	hlt
msgx:	db	13,10,'*** WBOOT ***',13,10,'$'

	org	bdosad
bdos:	mov	a,c
	cpi	2
	jz	f2
	cpi	9
	jz	f9
	ret
f2:	mov	a,e
	jmp	putc
f9:
prstr:	ldax	d
	cpi	'$'
	rz
	call	putc
	inx	d
	jmp	prstr
putc:	push	psw
w1:	in	lsr
	ani	20h
	jz	w1
	pop	psw
	out	uart
	ret
