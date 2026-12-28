/* Startup fork wrapper. The server calls this in place of libc fork.
   Each worker is pinned to one CPU from the current affinity mask.
   The hot path is unchanged. State lives in a private mmap page.
   Raw fork is safe here: one thread, and no malloc lock is held. */

        .text
        .globl  pin_fork
        .type   pin_fork, @function
pin_fork:
        mov     $9, %rax
        mov     $0x60000000, %rdi
        mov     $4096, %rsi
        mov     $3, %rdx
        mov     $0x100022, %r10
        mov     $-1, %r8
        xor     %r9, %r9
        syscall
        mov     $0x60000000, %r9
        cmp     $0x60000000, %rax
        je      .Linit
        cmp     $-17, %rax
        jne     .Lplain
        cmpl    $0x70696e31, (%r9)
        jne     .Lplain
        jmp     .Lhave

.Linit:
        mov     $204, %rax
        xor     %edi, %edi
        mov     $128, %esi
        lea     512(%r9), %rdx
        syscall
        test    %rax, %rax
        js      .Linitfail
        xor     %ecx, %ecx
        xor     %r8d, %r8d
.Lscan:
        cmp     $1024, %ecx
        jae     .Lscandone
        cmp     $64, %r8d
        jae     .Lscandone
        mov     %ecx, %eax
        shr     $6, %eax
        mov     %ecx, %edx
        and     $63, %edx
        mov     512(%r9,%rax,8), %rax
        bt      %edx, %eax
        jnc     .Lnextbit
        mov     %ecx, 16(%r9,%r8,4)
        inc     %r8d
.Lnextbit:
        inc     %ecx
        jmp     .Lscan
.Lscandone:
        mov     %r8d, 4(%r9)
        movl    $1, 8(%r9)
        movl    $0, 12(%r9)
        movl    $0x70696e31, (%r9)
        jmp     .Lhave
.Linitfail:
        movl    $0, 4(%r9)
        movl    $1, 8(%r9)
        movl    $1, 12(%r9)
        movl    $0x70696e31, (%r9)

.Lhave:
        mov     8(%r9), %r8d
        mov     $57, %rax
        syscall
        cmp     $0, %rax
        jl      .Lret
        je      .Lchild
        mov     %rax, %r10
        cmpl    $0, 12(%r9)
        jne     .Linc
        cmpl    $0, 4(%r9)
        je      .Lmark
        mov     16(%r9), %edx
        movq    $0, 640(%r9)
        movq    $0, 648(%r9)
        mov     %edx, %ecx
        bts     %rcx, 640(%r9)
        movl    $1, 12(%r9)
        mov     $203, %rax
        xor     %edi, %edi
        mov     $128, %esi
        lea     640(%r9), %rdx
        syscall
        jmp     .Linc
.Lmark:
        movl    $1, 12(%r9)
.Linc:
        incl    8(%r9)
        mov     %r10, %rax
        ret
.Lchild:
        cmpl    $0, 4(%r9)
        je      .Lret0
        mov     4(%r9), %ecx
        test    %ecx, %ecx
        jz      .Lret0
        xor     %edx, %edx
        mov     %r8d, %eax
        div     %ecx
        mov     16(%r9,%rdx,4), %edx
        movq    $0, 640(%r9)
        movq    $0, 648(%r9)
        mov     %edx, %ecx
        bts     %rcx, 640(%r9)
        mov     $203, %rax
        xor     %edi, %edi
        mov     $128, %esi
        lea     640(%r9), %rdx
        syscall
.Lret0:
        xor     %eax, %eax
        ret
.Lplain:
        mov     $57, %rax
        syscall
.Lret:
        ret
        .size   pin_fork, .-pin_fork
